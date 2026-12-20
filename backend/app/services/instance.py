"""State of this platform instance, for the self-hosted first-run setup."""

import base64
import hashlib
import hmac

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


def setup_code() -> str:
    """Returns the code that proves the first administrator installed the instance.

    Derived from ``SECRET_KEY``: whoever can read the server's logs or ``.env`` installed it, and
    nothing has to be stored, so every replica and every restart shows the same code. It reveals
    nothing about the key and is useless once the instance is set up.

    Returns:
        str: Code such as ``ABCD-EFGH-JKLM`` (60 random bits).
    """
    digest = hmac.new(
        get_settings().secret_key.get_secret_value().encode(),
        b"first-run-setup-code",
        hashlib.sha256,
    ).digest()
    raw = base64.b32encode(digest).decode()[:12]
    return "-".join(raw[i : i + 4] for i in range(0, 12, 4))


def setup_code_matches(candidate: str) -> bool:
    """Compares a typed setup code with the instance's, ignoring case, spaces and dashes.

    Args:
        candidate (str): Code typed by the person setting up the instance.

    Returns:
        bool: True when it is the instance's code.
    """

    def normalize(code: str) -> str:
        return "".join(ch for ch in code.upper() if ch.isalnum())

    # [Timing] Constant-time comparison: response times reveal nothing about the code
    return hmac.compare_digest(normalize(candidate), normalize(setup_code()))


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
