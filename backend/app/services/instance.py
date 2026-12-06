"""State of this platform instance, for the self-hosted first-run setup."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.auth import User

# [Concurrency] Arbitrary constant: only one first-run setup may run at a time
_SETUP_LOCK_ID = 7_355_608_422


def instance_needs_setup(db: Session) -> bool:
    """Tells whether a self-hosted instance still has to create its first administrator.

    Args:
        db (Session): Database session.

    Returns:
        bool: True for a self-hosted instance without any account.
    """
    if get_settings().deployment_mode != "self_hosted":
        return False
    return db.query(User.id).first() is None


def lock_setup(db: Session) -> None:
    """Serializes first-run setups until the current transaction ends.

    Args:
        db (Session): Database session whose transaction holds the lock.
    """
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": _SETUP_LOCK_ID})
