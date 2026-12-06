"""Health of the components a self-hosted instance depends on, for its administrator."""

import os
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cache import auth_cache
from app.core.config import get_settings
from app.services.storage_service import get_storage_backend


@dataclass(frozen=True)
class ComponentStatus:
    """State of one component.

    Attributes:
        ok (bool): Whether it works.
        detail (str): What was found, or why it fails.
    """

    ok: bool
    detail: str


def app_version() -> str:
    """Returns the running version, set in the published images.

    Returns:
        str: Version such as ``1.0.0``, or ``dev`` for a local build.
    """
    return os.environ.get("APP_VERSION", "dev")


def database_status(db: Session) -> ComponentStatus:
    """Checks PostgreSQL, pgvector and the schema version.

    Args:
        db (Session): Database session.

    Returns:
        ComponentStatus: Versions found, or the error.
    """
    try:
        server = db.execute(text("SHOW server_version")).scalar()
        vector = db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception as exc:
        db.rollback()
        return ComponentStatus(False, f"Database check failed: {exc}")
    if not vector:
        return ComponentStatus(False, f"PostgreSQL {server}, pgvector missing")
    return ComponentStatus(True, f"PostgreSQL {server}, pgvector {vector}, schema {revision}")


def cache_status() -> ComponentStatus:
    """Checks the Redis cache.

    Returns:
        ComponentStatus: Connected, or running on the in-memory fallback.
    """
    client = auth_cache._get_redis()
    if client is None:
        return ComponentStatus(False, "Redis unreachable: using the in-memory fallback")
    try:
        client.ping()
    except Exception as exc:
        return ComponentStatus(False, f"Redis error: {exc}")
    return ComponentStatus(True, "Redis connected")


def storage_status() -> ComponentStatus:
    """Checks that uploaded files can be written and read back.

    Returns:
        ComponentStatus: Storage backend and the result of a write test.
    """
    backend_name = get_settings().storage_backend
    probe = f"healthchecks/{uuid.uuid4().hex}.txt"
    try:
        storage = get_storage_backend()
        storage.put_bytes(probe, b"ok", "text/plain")
        readable = storage.get_bytes(probe) == b"ok"
        storage.delete(probe)
    except Exception as exc:
        return ComponentStatus(False, f"{backend_name} storage failed a write test: {exc}")
    if not readable:
        return ComponentStatus(False, f"{backend_name} storage did not return a written file")
    return ComponentStatus(True, f"{backend_name} storage writable")
