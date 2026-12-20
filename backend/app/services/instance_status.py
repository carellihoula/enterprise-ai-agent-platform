"""Health of the components a self-hosted instance depends on, for its administrator."""

import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cache import auth_cache
from app.core.config import get_settings
from app.models.instance import InstanceSetting
from app.services.storage_service import LocalStorageBackend, get_storage_backend, get_upload_dir

_LOW_DISK_BYTES = 1024**3
# [Backups] backup.sh is meant to run nightly: two days without one means the schedule broke
_STALE_BACKUP = timedelta(hours=48)
BACKUP_SECTION = "backup"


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


def _schema_head() -> str | None:
    """Returns the newest migration this version of the platform ships.

    Returns:
        str | None: Revision id, or None when the migration scripts cannot be found.
    """
    from alembic.script import ScriptDirectory

    from app.core.db_setup import DatabaseSetupError, _alembic_config

    try:
        return ScriptDirectory.from_config(_alembic_config()).get_current_head()
    except DatabaseSetupError:
        return None


def _format_size(size: int) -> str:
    """Formats a byte count for people.

    Args:
        size (int): Size in bytes.

    Returns:
        str: Size such as ``148 KB``, ``820 MB`` or ``12.4 GB``.
    """
    if size >= 1024**3:
        return f"{size / 1024**3:.1f} GB"
    if size >= 1024**2:
        return f"{size // 1024**2} MB"
    return f"{max(size, 0) // 1024} KB"


def database_status(db: Session) -> ComponentStatus:
    """Checks PostgreSQL, pgvector, the database size and the schema version.

    Args:
        db (Session): Database session.

    Returns:
        ComponentStatus: Versions and size found, or the error.
    """
    try:
        server = db.execute(text("SHOW server_version")).scalar()
        vector = db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        size = db.execute(text("SELECT pg_database_size(current_database())")).scalar()
        revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception as exc:
        db.rollback()
        return ComponentStatus(False, f"Database check failed: {exc}")
    if not vector:
        return ComponentStatus(False, f"PostgreSQL {server}, pgvector missing")
    head = _schema_head()
    # [Upgrades] A schema behind the code means the start-up migration did not run
    if head is not None and revision != head:
        return ComponentStatus(
            False,
            f"PostgreSQL {server}, pgvector {vector}, {_format_size(int(size or 0))}: schema "
            f"{revision} is behind this version ({head}). Restart the backend to upgrade it.",
        )
    return ComponentStatus(
        True,
        f"PostgreSQL {server}, pgvector {vector}, {_format_size(int(size or 0))}, "
        "schema up to date",
    )


def disk_status() -> ComponentStatus | None:
    """Checks the free space where uploaded files are written, with local storage.

    Returns:
        ComponentStatus | None: Free space, a warning below 1 GB, or None with S3 storage
            (or when the folder cannot be read).
    """
    if not isinstance(get_storage_backend(), LocalStorageBackend):
        return None
    try:
        free = shutil.disk_usage(get_upload_dir()).free
    except OSError:
        return None
    detail = f"{_format_size(free)} free for uploaded files"
    if free < _LOW_DISK_BYTES:
        return ComponentStatus(
            False, f"{detail}: uploads and knowledge base ingestion will soon fail"
        )
    return ComponentStatus(True, detail)


def backup_status(db: Session, now: datetime | None = None) -> ComponentStatus:
    """Reports the last backup made with backup.sh.

    Args:
        db (Session): Database session.
        now (datetime | None, optional): Current time, for tests. Defaults to now.

    Returns:
        ComponentStatus: When and what was backed up; not ok when there is none or it is
            older than two days.
    """
    row = db.get(InstanceSetting, BACKUP_SECTION)
    if row is None or not row.value.get("at"):
        return ComponentStatus(
            False, "No backup recorded. Run backup.sh and schedule it every night."
        )
    at = datetime.fromisoformat(str(row.value["at"]))
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    age = (now or datetime.now(UTC)) - at
    when = at.strftime("%Y-%m-%d %H:%M UTC")
    scope = "database, files and settings" if row.value.get("database") else "files and settings"
    size = row.value.get("size")
    detail = f"{when}: {scope}" + (f", {_format_size(int(size))}" if size else "")
    if age > _STALE_BACKUP:
        return ComponentStatus(
            False, f"Last backup {age.days} days ago ({detail}). Check the scheduled backup."
        )
    return ComponentStatus(True, detail)


def record_backup(db: Session, size: int, database: bool) -> None:
    """Remembers a backup just made by backup.sh, for the status page.

    Args:
        db (Session): Database session.
        size (int): Total size of the backup, in bytes.
        database (bool): Whether the database was included (False with the customer's own).
    """
    value = {"at": datetime.now(UTC).isoformat(), "size": size, "database": database}
    row = db.get(InstanceSetting, BACKUP_SECTION)
    if row is None:
        db.add(InstanceSetting(key=BACKUP_SECTION, value=value))
    else:
        row.value = value
    db.commit()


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
