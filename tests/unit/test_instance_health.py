"""Regression tests for the backup line of the instance status page."""

from datetime import UTC, datetime, timedelta

from app.core.database import SessionLocal
from app.models.instance import InstanceSetting
from app.services.instance_status import BACKUP_SECTION, backup_status, record_backup


def test_backup_status_flags_missing_and_stale_backups() -> None:
    """Checks that an administrator is warned when nightly backups stop."""
    with SessionLocal() as db:
        previous = db.get(InstanceSetting, BACKUP_SECTION)
        saved = dict(previous.value) if previous is not None else None
        try:
            if previous is not None:
                db.delete(previous)
                db.commit()
            assert backup_status(db).ok is False

            record_backup(db, size=5 * 1024**2, database=True)
            fresh = backup_status(db)
            assert fresh.ok is True
            assert "database, files and settings" in fresh.detail

            # [Schedule] Three days later the cron job has obviously stopped
            stale = backup_status(db, now=datetime.now(UTC) + timedelta(days=3))
            assert stale.ok is False
            assert "3 days ago" in stale.detail
        finally:
            row = db.get(InstanceSetting, BACKUP_SECTION)
            if saved is None and row is not None:
                db.delete(row)
            elif saved is not None and row is not None:
                row.value = saved
            elif saved is not None:
                db.add(InstanceSetting(key=BACKUP_SECTION, value=saved))
            db.commit()
