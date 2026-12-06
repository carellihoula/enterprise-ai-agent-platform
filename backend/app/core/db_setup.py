"""Prepares the database before the backend starts: installs it, or upgrades it.

Run by the container entrypoint (``python -m app.core.db_setup``) so that a self-hosted
instance installs and upgrades itself:

- empty database: the full schema is created from the models, then marked as current
  (``alembic stamp head``); the oldest migrations predate the models and cannot build a
  database from scratch;
- database already versioned: pending migrations are applied (``alembic upgrade head``);
- tables without a version: refused with an explanation, never guessed.

A PostgreSQL advisory lock makes concurrent starts (several replicas) wait for one another.
The pgvector extension, required by the knowledge bases, is checked first with a clear error.
"""

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

import app.models  # noqa: F401 - registers every model with the metadata
from app.core.config import get_settings
from app.core.database import Base, engine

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


_INSECURE_SECRET = "insecure-default-change-in-production"
_MIN_SECRET_LENGTH = 32


def check_instance_config() -> None:
    """Refuses to start a self-hosted instance with an unsafe configuration.

    Raises:
        DatabaseSetupError: If the secret key is the public default or too short; it signs
            sessions and encrypts the provider keys stored in the database.
    """
    settings = get_settings()
    if settings.deployment_mode != "self_hosted":
        return
    secret = settings.secret_key.get_secret_value()
    if secret == _INSECURE_SECRET or len(secret) < _MIN_SECRET_LENGTH:
        raise DatabaseSetupError(
            f"SECRET_KEY must be set to a random value of at least {_MIN_SECRET_LENGTH} "
            "characters (run install.sh, or: openssl rand -hex 32). Keep it safe: it encrypts "
            "the provider keys stored in the database."
        )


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
                return "upgraded"
            if app_tables:
                raise DatabaseSetupError(
                    "This database already has platform tables but no migration version, so "
                    "its schema cannot be trusted. Restore a backup or use an empty database."
                )
            Base.metadata.create_all(bind=connection)
            connection.commit()
            config.attributes["connection"] = connection
            command.stamp(config, "head")
            return "installed"
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _MIGRATION_LOCK_ID})
            connection.commit()


def main() -> int:
    """Command-line entry point used by the container before starting the API.

    Returns:
        int: Process exit code.
    """
    # [Container Logs] Plain output: Alembic reconfigures logging while it runs
    try:
        check_instance_config()
        outcome = prepare_database()
    except DatabaseSetupError as exc:
        print(f"[Database] ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"[Database] Schema {outcome}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
