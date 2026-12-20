"""Prepares the database before the backend starts: installs it, or upgrades it.

Run by the container entrypoint (``python -m app.core.db_setup``) so that a self-hosted
instance installs and upgrades itself:

- empty database: the full schema is created from the models, then marked as current
  (``alembic stamp head``); the oldest migrations predate the models and cannot build a
  database from scratch;
- database already versioned: pending migrations are applied (``alembic upgrade head``);
- tables without a version: refused with an explanation, never guessed.

A PostgreSQL advisory lock makes concurrent starts (several replicas) wait for one another.
The checks in ``app.core.preflight`` run first, so a misconfigured instance stops with an
explanation instead of a stack trace.
"""

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

import app.models  # noqa: F401 - registers every model with the metadata
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.preflight import (
    check_config,
    check_database,
    check_services,
    print_results,
    run_checks,
    wait_for_database,
)

# [Concurrency] Arbitrary constant shared by every replica of this application
_MIGRATION_LOCK_ID = 7_355_608_421


class DatabaseSetupError(RuntimeError):
    """Raised when the database cannot be prepared, with what to do about it."""


def _alembic_config() -> Config:
    """Finds the Alembic configuration of the repository or the container image.

    Returns:
        Config: Alembic configuration.

    Raises:
        DatabaseSetupError: If ``alembic.ini`` cannot be found.
    """
    for folder in Path(__file__).resolve().parents:
        candidate = folder / "alembic.ini"
        if candidate.is_file():
            return Config(str(candidate))
    raise DatabaseSetupError("alembic.ini not found next to the application.")


def _ensure_pgvector(connection: Connection) -> None:
    """Makes sure the pgvector extension is available.

    Args:
        connection (Connection): Open database connection.

    Raises:
        DatabaseSetupError: If the extension cannot be installed.
    """
    try:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        connection.commit()
    except Exception as exc:
        connection.rollback()
        raise DatabaseSetupError(
            "The pgvector extension is required (knowledge bases store their vectors in "
            "PostgreSQL). Use the bundled pgvector/pgvector image, or install pgvector on your "
            "PostgreSQL server and allow this user to run CREATE EXTENSION vector. "
            f"Details: {exc}"
        ) from exc


def prepare_database() -> str:
    """Installs or upgrades the database schema.

    Returns:
        str: What was done: ``installed`` or ``upgraded``.

    Raises:
        DatabaseSetupError: If the database is unusable or in an unknown state.
    """
    if engine.dialect.name != "postgresql":
        # [Development] SQLite test databases are created by the application itself
        Base.metadata.create_all(bind=engine)
        return "installed"
    config = _alembic_config()
    with engine.connect() as connection:
        connection.execute(text("SELECT pg_advisory_lock(:id)"), {"id": _MIGRATION_LOCK_ID})
        connection.commit()
        try:
            _ensure_pgvector(connection)
            tables = set(inspect(connection).get_table_names())
            app_tables = set(Base.metadata.tables) & tables
            if "alembic_version" in tables:
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                connection.commit()
                return "upgraded"
            if app_tables:
                raise DatabaseSetupError(
                    "This database already has platform tables but no migration version, so "
                    "its schema cannot be trusted. Restore a backup or use an empty database."
                )
            # [Atomic Setup] Tables and version marker are committed together: a failure in
            # between would leave tables without a version, which the next start refuses
            Base.metadata.create_all(bind=connection)
            config.attributes["connection"] = connection
            command.stamp(config, "head")
            connection.commit()
            return "installed"
        finally:
            # [Error Path] Undo what a failed step left open, so the unlock runs and the
            # original error is the one reported
            connection.rollback()
            connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _MIGRATION_LOCK_ID})
            connection.commit()


def announce_setup_code() -> None:
    """Prints the setup code while the instance still waits for its first administrator."""
    from app.core.database import SessionLocal
    from app.services.instance import instance_needs_setup, setup_code

    with SessionLocal() as db:
        if not instance_needs_setup(db):
            return
    # [Discoverability] install.sh and the docs read this exact line
    print(
        f"[Setup] Setup code: {setup_code()}  (asked when creating the administrator at "
        f"{get_settings().frontend_url})"
    )


def main() -> int:
    """Command-line entry point used by the container before starting the API.

    Returns:
        int: Process exit code.
    """
    # [External DB] A database started at the same time may need a moment to accept connections
    wait_for_database(float(os.environ.get("DATABASE_WAIT_SECONDS", "60")))
    checks = [check_database, check_services]
    if get_settings().deployment_mode == "self_hosted":
        checks.insert(0, check_config)
    results = run_checks(checks)
    print_results(results, prefix="[Preflight] ")
    if any(result.level == "fail" for result in results):
        print(
            "[Preflight] The platform cannot start. Fix the problems above, then restart. "
            "Full report: docker compose run --rm backend doctor"
        )
        return 1
    # [Container Logs] Plain output: Alembic reconfigures logging while it runs
    try:
        outcome = prepare_database()
    except DatabaseSetupError as exc:
        print(f"[Database] ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"[Database] Schema {outcome}.")
    announce_setup_code()
    return 0


if __name__ == "__main__":
    sys.exit(main())
