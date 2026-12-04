"""SQL storage of spreadsheet tables and the guarded read-only query path used by agents.

Each workspace gets its own Postgres schema (``kbt_<workspace>``) and a ``NOLOGIN`` reader role
that only has ``USAGE`` on that schema and ``SELECT`` on its tables. A query from an agent:

1. must be a single statement;
2. runs in a ``READ ONLY`` transaction with short statement and lock timeouts;
3. runs under the workspace reader role, so writes and other workspaces' tables are refused by
   Postgres itself, not by inspecting the query text;
4. is planned with ``EXPLAIN`` first, and every relation in the plan must be one of the tables
   of the agent's knowledge bases;
5. is wrapped in an outer ``LIMIT`` so at most a few hundred rows come back.
"""

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    MetaData,
    Numeric,
    Table,
    Text,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.knowledge import KnowledgeTable
from app.services.knowledge.table_extractor import ExtractedTable

logger = logging.getLogger(__name__)

QUERY_TIMEOUT_MS = 5000
MAX_RESULT_ROWS = 200
_IDENTIFIER_MAX = 50
_SAFE_IDENTIFIER_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")
_INSERT_BATCH = 1000


class TableQueryError(ValueError):
    """Raised with a message meant for the agent when a table query is refused or fails."""


@dataclass
class QueryResult:
    """Rows returned by a table query.

    Attributes:
        columns (list[str]): Column names of the result.
        rows (list[list[Any]]): Result rows (at most ``MAX_RESULT_ROWS``).
        truncated (bool): True when more rows existed than returned.
    """

    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


def workspace_schema(workspace_id: str) -> str:
    """Returns the Postgres schema holding a workspace's spreadsheet tables.

    Args:
        workspace_id (str): Workspace UUID.

    Returns:
        str: Schema name.
    """
    return f"kbt_{workspace_id.replace('-', '').lower()}"


def workspace_reader_role(workspace_id: str) -> str:
    """Returns the read-only role used to run a workspace's table queries.

    Args:
        workspace_id (str): Workspace UUID.

    Returns:
        str: Role name.
    """
    return f"{workspace_schema(workspace_id)}_reader"


def to_identifier(label: str, fallback: str) -> str:
    """Turns an arbitrary label into a safe lower-case SQL identifier.

    Accents are removed and anything outside ``[a-z0-9_]`` becomes ``_``, so a malicious header
    can never inject SQL; identifiers are also always quoted when used.

    Args:
        label (str): Original label (column header, sheet or file name).
        fallback (str): Identifier used when nothing usable remains.

    Returns:
        str: Identifier matching ``[a-z_][a-z0-9_]*``.
    """
    ascii_label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_label.lower()).strip("_")[:_IDENTIFIER_MAX]
    if not slug:
        slug = fallback
    if slug[0].isdigit():
        slug = f"c_{slug}"
    return slug


def sql_column_names(labels: list[str]) -> list[str]:
    """Builds unique SQL column names from header labels.

    Args:
        labels (list[str]): Original header labels.

    Returns:
        list[str]: Unique identifiers, in the same order.
    """
    names: list[str] = []
    for position, label in enumerate(labels, start=1):
        base = to_identifier(label, f"column_{position}")
        name, suffix = base, 2
        while name in names:
            name = f"{base}_{suffix}"
            suffix += 1
        names.append(name)
    return names


def sql_table_name(filename: str, table: ExtractedTable, document_id: str) -> str:
    """Builds a readable, unique table name for a spreadsheet table.

    Args:
        filename (str): Source file name.
        table (ExtractedTable): Extracted table.
        document_id (str): Source document UUID (uniqueness suffix).

    Returns:
        str: Table name of at most 63 characters.
    """
    stem = filename.rsplit(".", 1)[0]
    parts = [to_identifier(stem, "file")[:20]]
    sheet = to_identifier(table.sheet, "sheet")[:20]
    if sheet != parts[0]:
        parts.append(sheet)
    parts.append(f"t{table.index + 1}")
    parts.append(document_id.replace("-", "")[:8])
    return "_".join(parts)[:63]


def _quote(identifier: str) -> str:
    """Quotes a validated identifier.

    Args:
        identifier (str): Identifier built by this module.

    Returns:
        str: Double-quoted identifier.

    Raises:
        ValueError: If the identifier is not safe.
    """
    if not _SAFE_IDENTIFIER_RE.match(identifier):
        raise ValueError(f"Unsafe SQL identifier: {identifier!r}")
    return f'"{identifier}"'


def ensure_workspace_schema(connection: Connection, workspace_id: str) -> bool:
    """Creates the workspace schema and its reader role if needed.

    Args:
        connection (Connection): Connection inside a transaction.
        workspace_id (str): Workspace UUID.

    Returns:
        bool: True when the reader role is available (False on databases where the
        application user may not create roles).
    """
    schema = _quote(workspace_schema(workspace_id))
    role_name = workspace_reader_role(workspace_id)
    role = _quote(role_name)
    connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
    connection.execute(text(f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC"))
    try:
        with connection.begin_nested():
            exists = connection.execute(
                text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": role_name}
            ).scalar()
            if not exists:
                connection.execute(text(f"CREATE ROLE {role} NOLOGIN NOINHERIT"))
            connection.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO {role}"))
            # [SET ROLE] The application user must be a member to switch to the reader role
            connection.execute(text(f"GRANT {role} TO CURRENT_USER"))
        return True
    except Exception as exc:
        logger.warning(
            "[Knowledge] Cannot manage role %s (%s); table queries rely on read-only "
            "transactions and plan checks only",
            role_name,
            exc,
        )
        return False


def _column_type(kind: str, values: list[Any]) -> Any:
    """Maps an inferred column kind to a SQL type.

    Args:
        kind (str): Inferred kind (number, date, boolean, text).
        values (list[Any]): Typed values of the column.

    Returns:
        Any: SQLAlchemy type instance.
    """
    if kind == "number":
        return Numeric()
    if kind == "date":
        has_time = any(isinstance(value, datetime) for value in values)
        return DateTime() if has_time else Date()
    if kind == "boolean":
        return Boolean()
    return Text()


def create_sql_table(
    connection: Connection,
    workspace_id: str,
    table_name: str,
    column_names: list[str],
    table: ExtractedTable,
) -> None:
    """Creates and fills the SQL table of one spreadsheet table.

    Args:
        connection (Connection): Connection inside a transaction.
        workspace_id (str): Workspace UUID.
        table_name (str): SQL table name.
        column_names (list[str]): SQL column names.
        table (ExtractedTable): Extracted rows and types.
    """
    schema = workspace_schema(workspace_id)
    _quote(table_name)
    metadata = MetaData(schema=schema)
    sql_table = Table(
        table_name,
        metadata,
        *[
            Column(name, _column_type(kind, [row[i] for row in table.typed_rows]))
            for i, (name, kind) in enumerate(zip(column_names, table.types, strict=True))
        ],
    )
    sql_table.drop(connection, checkfirst=True)
    sql_table.create(connection)
    records = [dict(zip(column_names, row, strict=True)) for row in table.typed_rows]
    for start in range(0, len(records), _INSERT_BATCH):
        connection.execute(sql_table.insert(), records[start : start + _INSERT_BATCH])


def grant_reader(connection: Connection, workspace_id: str, table_name: str) -> None:
    """Grants SELECT on one table to the workspace reader role.

    Args:
        connection (Connection): Connection inside a transaction.
        workspace_id (str): Workspace UUID.
        table_name (str): SQL table name.
    """
    connection.execute(
        text(
            f"GRANT SELECT ON {_quote(workspace_schema(workspace_id))}.{_quote(table_name)} "
            f"TO {_quote(workspace_reader_role(workspace_id))}"
        )
    )


def drop_sql_tables(db: Session, tables: list[KnowledgeTable]) -> None:
    """Drops the SQL tables of registry rows and deletes the rows (caller commits).

    Args:
        db (Session): Database session.
        tables (list[KnowledgeTable]): Registry rows to remove.
    """
    for row in tables:
        db.execute(text(f"DROP TABLE IF EXISTS {_quote(row.schema_name)}.{_quote(row.table_name)}"))
        db.delete(row)


def _plan_relations(plan: Any) -> set[tuple[str, str]]:
    """Collects every ``(schema, relation)`` read by an ``EXPLAIN (FORMAT JSON)`` plan.

    Args:
        plan (Any): Parsed JSON plan (nested dicts and lists).

    Returns:
        set[tuple[str, str]]: Relations referenced by the plan.
    """
    found: set[tuple[str, str]] = set()
    stack = [plan]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if "Relation Name" in node:
                found.add((str(node.get("Schema", "")), str(node["Relation Name"])))
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return found


def _single_statement(sql: str) -> str:
    """Normalizes a query and rejects anything but a single SELECT statement.

    Args:
        sql (str): Query written by the agent.

    Returns:
        str: Query without trailing semicolons.

    Raises:
        TableQueryError: If the query is empty, has several statements or is not a SELECT.
    """
    statement = sql.strip().rstrip(";").strip()
    if not statement:
        raise TableQueryError("The query is empty.")
    if ";" in statement:
        raise TableQueryError("Only one SQL statement is allowed.")
    first_word = statement.split(None, 1)[0].lower()
    if first_word not in {"select", "with"}:
        raise TableQueryError("Only read-only SELECT queries are allowed.")
    return statement


def _execute_raw(connection: Connection, sql: str) -> tuple[list[str], list[list[Any]]]:
    """Executes SQL written by an agent through the DBAPI cursor, without parameters.

    Without parameters the driver leaves ``%`` untouched, so ``LIKE 'N%'`` works as written.

    Args:
        connection (Connection): Connection inside the guarded transaction.
        sql (str): Statement to run.

    Returns:
        tuple[list[str], list[list[Any]]]: Column names and rows.
    """
    cursor = connection.connection.cursor()
    try:
        cursor.execute(sql)
        columns = [description[0] for description in cursor.description or []]
        return columns, [list(row) for row in cursor.fetchall()]
    finally:
        cursor.close()


def run_readonly_query(
    workspace_id: str,
    allowed: set[tuple[str, str]],
    sql: str,
    max_rows: int = MAX_RESULT_ROWS,
    timeout_ms: int = QUERY_TIMEOUT_MS,
) -> QueryResult:
    """Runs an agent's query on the workspace tables under every guard listed above.

    Args:
        workspace_id (str): Workspace UUID of the agent.
        allowed (set[tuple[str, str]]): ``(schema, table)`` pairs of the agent's knowledge bases.
        sql (str): SELECT query.
        max_rows (int): Maximum rows returned.
        timeout_ms (int): Statement timeout in milliseconds.

    Returns:
        QueryResult: Result rows.

    Raises:
        TableQueryError: If the query is refused or fails.
    """
    statement = _single_statement(sql)
    schema = workspace_schema(workspace_id)
    role_name = workspace_reader_role(workspace_id)
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text(f"SET LOCAL statement_timeout = {int(timeout_ms)}"))
            connection.execute(text("SET LOCAL lock_timeout = 1000"))
            has_role = bool(
                connection.execute(
                    text(
                        "SELECT pg_has_role(current_user, oid, 'MEMBER') "
                        "FROM pg_roles WHERE rolname = :role"
                    ),
                    {"role": role_name},
                ).scalar()
            )
            if has_role:
                connection.execute(text(f"SET LOCAL ROLE {_quote(role_name)}"))
            connection.execute(text(f"SET LOCAL search_path TO {_quote(schema)}"))

            _, plan_rows = _execute_raw(connection, f"EXPLAIN (FORMAT JSON, VERBOSE) {statement}")
            plan_row = plan_rows[0][0] if plan_rows else []
            plan = json.loads(plan_row) if isinstance(plan_row, str) else plan_row
            for relation in _plan_relations(plan):
                if relation not in allowed:
                    raise TableQueryError(f"Table {relation[1]!r} is not available to this agent.")

            columns, rows = _execute_raw(
                connection, f"SELECT * FROM ({statement}) AS agent_query LIMIT {int(max_rows) + 1}"
            )
        except TableQueryError:
            transaction.rollback()
            raise
        except Exception as exc:
            transaction.rollback()
            message = str(getattr(exc, "orig", exc)).splitlines()[0]
            raise TableQueryError(f"The query failed: {message}") from exc
        transaction.rollback()
    return QueryResult(columns=columns, rows=rows[:max_rows], truncated=len(rows) > max_rows)
