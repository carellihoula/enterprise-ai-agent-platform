"""The ``query_tables`` agent tool: exact SQL calculations on spreadsheet tables.

Similarity search cannot reliably answer "total sales in March". This tool lets the agent run a
read-only SELECT on the SQL tables loaded from its knowledge bases' CSV and Excel files. The
tool description lists the available tables and columns (with their original headers), and
every query goes through the guards of ``table_store.run_readonly_query``.
"""

import asyncio
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.engine.tool_metadata import READ_ONLY
from app.models.knowledge import KnowledgeTable
from app.services.knowledge.table_store import (
    MAX_RESULT_ROWS,
    QueryResult,
    TableQueryError,
    run_readonly_query,
)

logger = logging.getLogger(__name__)

QUERY_TOOL_NAME = "query_tables"
# [Prompt Budget] Beyond this many tables the agent finds them through search_knowledge
_MAX_TABLES_IN_DESCRIPTION = 25


class _QueryTablesArgs(BaseModel):
    """Arguments of the ``query_tables`` tool."""

    sql: str = Field(
        ...,
        description="One PostgreSQL SELECT query on the tables listed in the tool description",
    )


def _format_value(value: Any) -> str:
    """Renders a SQL value for a Markdown table cell.

    Args:
        value (Any): Value returned by Postgres.

    Returns:
        str: Display text.
    """
    if value is None:
        return ""
    if isinstance(value, Decimal):
        text = format(value.normalize(), "f")
        return text
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_result(result: QueryResult) -> str:
    """Renders a query result as a Markdown table for the model.

    Args:
        result (QueryResult): Query result.

    Returns:
        str: Markdown table with a truncation note when needed.
    """
    if not result.rows:
        return "The query returned no rows."
    lines = [
        "| " + " | ".join(result.columns) + " |",
        "| " + " | ".join("---" for _ in result.columns) + " |",
    ]
    lines.extend("| " + " | ".join(_format_value(v) for v in row) + " |" for row in result.rows)
    if result.truncated:
        lines.append(f"\n(Only the first {MAX_RESULT_ROWS} rows are shown; aggregate in SQL.)")
    return "\n".join(lines)


def _describe_tables(tables: list[KnowledgeTable], filenames: dict[str, str]) -> str:
    """Lists tables and columns for the tool description.

    Args:
        tables (list[KnowledgeTable]): Registry rows.
        filenames (dict[str, str]): Source file name by document id.

    Returns:
        str: One block per table.
    """
    blocks: list[str] = []
    for table in tables[:_MAX_TABLES_IN_DESCRIPTION]:
        columns = ", ".join(
            f"{column['name']} ({column['type']}"
            + (f', "{column["label"]}"' if column["label"] != column["name"] else "")
            + ")"
            for column in table.columns
        )
        source = f"{filenames.get(table.document_id, '?')}, sheet {table.sheet_name}"
        blocks.append(f"- {table.table_name} [{source}, {table.row_count} rows]: {columns}")
    if len(tables) > _MAX_TABLES_IN_DESCRIPTION:
        blocks.append(
            f"- ... {len(tables) - _MAX_TABLES_IN_DESCRIPTION} more tables: use search_knowledge "
            "to find their schema."
        )
    return "\n".join(blocks)


def build_table_query_tool(
    db: Session, workspace_id: str, knowledge_base_ids: list[str]
) -> StructuredTool | None:
    """Builds the ``query_tables`` tool when the agent's knowledge bases hold tables.

    Args:
        db (Session): Database session.
        workspace_id (str): Agent's workspace UUID.
        knowledge_base_ids (list[str]): Knowledge bases the agent may read.

    Returns:
        StructuredTool | None: The tool, or None when there is no table.
    """
    if not knowledge_base_ids:
        return None
    from app.models.knowledge import KnowledgeDocument

    tables = (
        db.query(KnowledgeTable)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeTable.document_id)
        .filter(
            KnowledgeTable.workspace_id == workspace_id,
            KnowledgeTable.knowledge_base_id.in_(knowledge_base_ids),
            KnowledgeDocument.status == "ready",
        )
        .order_by(KnowledgeTable.created_at)
        .all()
    )
    if not tables:
        return None
    filenames = dict(
        db.query(KnowledgeDocument.id, KnowledgeDocument.filename)
        .filter(KnowledgeDocument.id.in_({table.document_id for table in tables}))
        .all()
    )
    allowed = {(table.schema_name, table.table_name) for table in tables}

    async def _run(sql: str) -> str:
        """Runs the agent's query under the read-only guards.

        Args:
            sql (str): SELECT query.

        Returns:
            str: Markdown result or a refusal message.
        """
        try:
            result = await asyncio.to_thread(run_readonly_query, workspace_id, allowed, sql)
        except TableQueryError as exc:
            return f"Query refused or failed: {exc}"
        return format_result(result)

    description = (
        "Run one read-only PostgreSQL SELECT on tables loaded from the CSV and Excel files "
        "attached to this agent. Use it for exact numbers: totals, averages, counts, filters, "
        "rankings. Quote column names exactly as listed; numbers are NUMERIC and dates are DATE. "
        f"At most {MAX_RESULT_ROWS} rows are returned. Cite the file and sheet in the answer.\n"
        f"Tables:\n{_describe_tables(tables, filenames)}"
    )
    return StructuredTool.from_function(
        coroutine=_run,
        name=QUERY_TOOL_NAME,
        description=description,
        args_schema=_QueryTablesArgs,
        metadata=dict(READ_ONLY),
    )
