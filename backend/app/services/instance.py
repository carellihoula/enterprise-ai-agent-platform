"""State of this platform instance, for the self-hosted first-run setup."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.auth import User, Workspace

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


def instance_organization(db: Session) -> Workspace | None:
    """Returns the organization of a self-hosted instance, created at first setup.

    Args:
        db (Session): Database session.

    Returns:
        Workspace | None: The organization, or None outside self-hosted mode.
    """
    if get_settings().deployment_mode != "self_hosted":
        return None
    return (
        db.query(Workspace)
        .filter(Workspace.plan_tier == "self_hosted")
        .order_by(Workspace.created_at.asc())
        .first()
    )


def oidc_redirect_uri() -> str:
    """Builds the address the identity provider sends people back to after sign-in.

    Returns:
        str: ``OIDC_REDIRECT_URI`` when set, otherwise the callback on the public URL.
    """
    settings = get_settings()
    if settings.oidc_redirect_uri:
        return settings.oidc_redirect_uri
    return f"{settings.backend_url.rstrip('/')}{settings.api_v1_prefix}/auth/oidc/callback"
