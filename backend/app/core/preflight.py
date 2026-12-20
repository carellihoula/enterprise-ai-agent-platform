"""Checks that a self-hosted instance can run, with an explanation for each problem.

Used in two places:

- at container start, before the database is prepared (``app.core.db_setup``): a failed check
  stops the start with a readable message instead of a stack trace;
- on demand, as ``doctor`` (``docker compose run --rm backend doctor``): prints every check,
  changes nothing, and works even when the backend cannot start.

Each check returns ``ok``, ``warn`` (the platform runs with a limitation) or ``fail`` (it
cannot run).
"""

import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

Level = Literal["ok", "warn", "fail"]

# [Compatibility] pgvector 0.5 added the HNSW indexes the knowledge bases create
_MIN_PGVECTOR = (0, 5)
_MIN_POSTGRES_MAJOR = 13
_LOW_DISK_BYTES = 1024**3
_INSECURE_SECRET = "insecure-default-change-in-production"
_MIN_SECRET_LENGTH = 32


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one check.

    Attributes:
        name (str): What was checked, e.g. ``Database``.
        level (Level): ``ok``, ``warn`` or ``fail``.
        detail (str): What was found, and for a problem what to do about it.
    """

    name: str
    level: Level
    detail: str


def explain_connection_error(error: Exception) -> str:
    """Turns a PostgreSQL connection error into a cause and a fix.

    Args:
        error (Exception): Error raised while connecting.

    Returns:
        str: Explanation for the administrator, with the original message at the end.
    """
    message = str(getattr(error, "orig", None) or error).strip()
    lowered = message.lower()
    hints = [
        (
            ("could not translate host name", "name or service not known", "nodename nor servname"),
            "The database host name cannot be resolved. Check the host in DATABASE_URL.",
        ),
        (
            ("connection refused",),
            "Nothing accepts connections at this host and port. Check that PostgreSQL is "
            "running, the port in DATABASE_URL, and that it listens on the network "
            "(listen_addresses).",
        ),
        (
            ("timeout expired", "timed out"),
            "The database did not answer in time. A firewall or security group probably "
            "blocks the port between this server and the database.",
        ),
        (
            ("password authentication failed",),
            "The user or password in DATABASE_URL is wrong. Special characters in the password "
            "must be URL-encoded (@ becomes %40, : becomes %3A, / becomes %2F).",
        ),
        (
            ("no pg_hba.conf entry",),
            "PostgreSQL refuses connections from this server. Add this server to pg_hba.conf, "
            "or add ?sslmode=require to DATABASE_URL if the server only accepts SSL.",
        ),
        (
            ("does not exist",),
            "The database or user in DATABASE_URL does not exist. Create them first "
            "(docs/self-hosted.md#use-your-own-postgresql).",
        ),
        (
            ("ssl",),
            "The SSL settings do not match the server. Adjust sslmode in DATABASE_URL "
            "(for example ?sslmode=require).",
        ),
    ]
    for markers, hint in hints:
        if any(marker in lowered for marker in markers):
            return f"{hint} Details: {message}"
    return f"Cannot connect to the database. Details: {message}"


def _probe_engine() -> Engine:
    """Builds a short-lived engine that gives up quickly when the server does not answer.

    Returns:
        Engine: Engine for the configured database, without connection pooling.
    """
    url = make_url(get_settings().database_url.get_secret_value())
    # [Responsiveness] The default libpq timeout waits minutes on a filtered port
    connect_args = {"connect_timeout": 5} if url.get_backend_name() == "postgresql" else {}
    return create_engine(url, connect_args=connect_args, poolclass=NullPool)


def _parse_version(raw: str) -> tuple[int, ...]:
    """Reads the leading numbers of a version string such as ``0.8.0`` or ``16.4 (Debian)``.

    Args:
        raw (str): Version string.

    Returns:
        tuple[int, ...]: Numeric parts, empty when none can be read.
    """
    parts: list[int] = []
    for piece in raw.split()[0].split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def _pgvector_result(connection: Connection) -> CheckResult:
    """Checks that pgvector is installed, or can be, in a recent enough version.

    Args:
        connection (Connection): Open PostgreSQL connection.

    Returns:
        CheckResult: Installed or available version, or what is missing.
    """
    installed = connection.execute(
        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
    ).scalar()
    available = connection.execute(
        text("SELECT default_version FROM pg_available_extensions WHERE name = 'vector'")
    ).scalar()
    version = installed or available
    if not version:
        return CheckResult(
            "pgvector",
            "fail",
            "The pgvector extension is not available on this PostgreSQL server. Install it "
            "(Amazon RDS, Azure and Cloud SQL provide it), or use the bundled database.",
        )
    if _parse_version(version) < _MIN_PGVECTOR:
        return CheckResult(
            "pgvector",
            "fail",
            f"pgvector {version} is too old: version 0.5 or newer is required "
            "(ALTER EXTENSION vector UPDATE).",
        )
    if installed:
        return CheckResult("pgvector", "ok", f"pgvector {installed}")
    return CheckResult(
        "pgvector",
        "ok",
        f"pgvector {available} available, installed on first start. If this user may not run "
        "CREATE EXTENSION, ask your database administrator to run CREATE EXTENSION vector once.",
    )


def _privileges_result(connection: Connection) -> CheckResult:
    """Checks the rights the platform needs on its database.

    Args:
        connection (Connection): Open PostgreSQL connection.

    Returns:
        CheckResult: ``fail`` without the right to create tables, ``warn`` without the rights
            spreadsheets need (schemas and roles).
    """
    can_create_tables = connection.execute(
        text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
    ).scalar()
    if not can_create_tables:
        return CheckResult(
            "Database rights",
            "fail",
            "This user cannot create tables in the public schema. Make it the owner of the "
            "database, or run GRANT CREATE ON SCHEMA public TO <user>.",
        )
    can_create_schemas = connection.execute(
        text("SELECT has_database_privilege(current_user, current_database(), 'CREATE')")
    ).scalar()
    can_create_roles = connection.execute(
        text("SELECT rolsuper OR rolcreaterole FROM pg_roles WHERE rolname = current_user")
    ).scalar()
    if not (can_create_schemas and can_create_roles):
        return CheckResult(
            "Database rights",
            "warn",
            "Spreadsheets uploaded to knowledge bases will fail: this user needs CREATE on the "
            "database and the CREATEROLE attribute (ALTER ROLE <user> CREATEROLE).",
        )
    return CheckResult("Database rights", "ok", "Can create tables, schemas and roles")


def _schema_result(connection: Connection) -> CheckResult:
    """Reports the state of the platform's tables.

    Args:
        connection (Connection): Open database connection.

    Returns:
        CheckResult: Empty, current, to be upgraded, or in an unknown state.
    """
    from alembic.script import ScriptDirectory

    import app.models  # noqa: F401 - registers every model with the metadata
    from app.core.database import Base
    from app.core.db_setup import _alembic_config

    tables = set(inspect(connection).get_table_names())
    if "alembic_version" in tables:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
        if current == head:
            return CheckResult("Schema", "ok", f"Up to date ({current})")
        return CheckResult("Schema", "ok", f"Version {current}, upgraded to {head} on start")
    if set(Base.metadata.tables) & tables:
        return CheckResult(
            "Schema",
            "fail",
            "The database has platform tables but no migration version, so its schema cannot "
            "be trusted. Restore a backup or use an empty database.",
        )
    return CheckResult("Schema", "ok", "Empty database, installed on first start")


def check_database(engine: Engine | None = None) -> list[CheckResult]:
    """Connects to the database and checks version, pgvector, rights and schema.

    Args:
        engine (Engine | None, optional): Engine to use. Defaults to a short-timeout probe
            engine for the configured database.

    Returns:
        list[CheckResult]: One result per aspect; a single ``fail`` when it cannot connect.
    """
    engine = engine or _probe_engine()
    target = engine.url.render_as_string(hide_password=True)
    try:
        with engine.connect() as connection:
            if engine.dialect.name != "postgresql":
                return [
                    CheckResult("Database", "warn", f"{target}: not PostgreSQL (development only)")
                ]
            raw_version = str(connection.execute(text("SHOW server_version")).scalar())
            results = [CheckResult("Database", "ok", f"PostgreSQL {raw_version} at {target}")]
            major = (_parse_version(raw_version) or (0,))[0]
            if major < _MIN_POSTGRES_MAJOR:
                results[0] = CheckResult(
                    "Database",
                    "fail",
                    f"PostgreSQL {raw_version} is too old: version {_MIN_POSTGRES_MAJOR} or newer "
                    "is required (16 is the tested one).",
                )
                return results
            results.append(_pgvector_result(connection))
            results.append(_privileges_result(connection))
            results.append(_schema_result(connection))
            return results
    except OperationalError as exc:
        return [CheckResult("Database", "fail", f"{target}: {explain_connection_error(exc)}")]
    finally:
        engine.dispose()


def wait_for_database(timeout_seconds: float, interval_seconds: float = 2.0) -> None:
    """Waits for the database to accept connections, for databases that start slowly.

    Args:
        timeout_seconds (float): How long to keep trying.
        interval_seconds (float, optional): Pause between attempts. Defaults to 2.0.
    """
    deadline = time.monotonic() + timeout_seconds
    engine = _probe_engine()
    try:
        while True:
            try:
                with engine.connect():
                    return
            except OperationalError:
                if time.monotonic() >= deadline:
                    return
                time.sleep(interval_seconds)
    finally:
        engine.dispose()


def check_config() -> list[CheckResult]:
    """Checks the settings that break a self-hosted instance in non-obvious ways.

    Returns:
        list[CheckResult]: Secret key and sign-in cookie results.
    """
    settings = get_settings()
    results = []
    secret = settings.secret_key.get_secret_value()
    if secret == _INSECURE_SECRET or len(secret) < _MIN_SECRET_LENGTH:
        results.append(
            CheckResult(
                "Secret key",
                "fail",
                f"SECRET_KEY must be a random value of at least {_MIN_SECRET_LENGTH} characters "
                "(run install.sh, or: openssl rand -hex 32). Keep it safe: it encrypts the "
                "provider keys stored in the database.",
            )
        )
    else:
        results.append(CheckResult("Secret key", "ok", "Set"))

    parts = urlsplit(settings.frontend_url)
    # [Browsers] Secure cookies are refused over plain HTTP, except on localhost
    if (
        settings.cookie_secure
        and parts.scheme == "http"
        and parts.hostname
        not in (
            "localhost",
            "127.0.0.1",
        )
    ):
        results.append(
            CheckResult(
                "Sign-in",
                "fail",
                f"PUBLIC_URL is {settings.frontend_url} (HTTP) but COOKIE_SECURE is true: "
                "browsers drop the session cookie and nobody can stay signed in. Serve the "
                "platform over HTTPS, or set COOKIE_SECURE=false on a trusted network.",
            )
        )
    else:
        results.append(CheckResult("Sign-in", "ok", f"Public URL {settings.frontend_url}"))
    return results


def check_services() -> list[CheckResult]:
    """Checks Redis, file storage and free disk space.

    Returns:
        list[CheckResult]: One result per service.
    """
    from app.services.instance_status import cache_status, storage_status
    from app.services.storage_service import (
        LocalStorageBackend,
        get_storage_backend,
        get_upload_dir,
    )

    results = []
    cache = cache_status()
    results.append(
        CheckResult(
            "Redis",
            "ok" if cache.ok else "warn",
            cache.detail
            if cache.ok
            else f"{cache.detail}. Rate limits and sign-in caches are kept per process.",
        )
    )
    storage = storage_status()
    results.append(CheckResult("File storage", "ok" if storage.ok else "fail", storage.detail))

    if isinstance(get_storage_backend(), LocalStorageBackend):
        try:
            free = shutil.disk_usage(get_upload_dir()).free
        except OSError:
            free = None
        if free is not None:
            level: Level = "warn" if free < _LOW_DISK_BYTES else "ok"
            detail = f"{free / 1024**3:.1f} GB free for uploaded files"
            if level == "warn":
                detail += ": uploads and knowledge base ingestion will soon fail"
            results.append(CheckResult("Disk space", level, detail))
    return results


def run_checks(groups: list[Callable[[], list[CheckResult]]]) -> list[CheckResult]:
    """Runs groups of checks, turning an unexpected error into a failed result.

    Args:
        groups (list[Callable[[], list[CheckResult]]]): Check functions to run in order.

    Returns:
        list[CheckResult]: Every result, in order.
    """
    results: list[CheckResult] = []
    for group in groups:
        try:
            results.extend(group())
        except Exception as exc:
            results.append(CheckResult(group.__name__, "fail", f"Check crashed: {exc}"))
    return results


def print_results(results: list[CheckResult], prefix: str = "") -> None:
    """Prints results one per line, in order, on standard output.

    Args:
        results (list[CheckResult]): Results to print.
        prefix (str, optional): Text before each line, e.g. ``[Preflight] ``. Defaults to "".
    """
    labels = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}
    for result in results:
        print(f"{prefix}{labels[result.level]}  {result.name}: {result.detail}")


def main() -> int:
    """Doctor command: prints every check without changing anything.

    Returns:
        int: 1 when a check failed, otherwise 0.
    """
    results = run_checks([check_config, check_database, check_services])
    print_results(results)
    failed = sum(result.level == "fail" for result in results)
    warned = sum(result.level == "warn" for result in results)
    print()
    if failed:
        print(f"{failed} problem(s) prevent the platform from running, {warned} warning(s).")
        return 1
    print(f"Ready to run, {warned} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
