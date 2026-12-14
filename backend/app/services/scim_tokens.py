"""The bearer token a company directory uses to provision accounts through SCIM.

The instance has at most one token. Only its hash is stored: the token is shown once when an
administrator creates it, then pasted into the directory (Microsoft Entra ID, Okta...).
"""

import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.auth import hash_token
from app.core.database import SessionLocal
from app.models.instance import InstanceSetting

SCIM_SECTION = "scim"
_TOKEN_PREFIX = "scim_"


@dataclass(frozen=True)
class ScimTokenStatus:
    """Whether directory provisioning is enabled.

    Attributes:
        enabled (bool): A token exists, so the directory can provision accounts.
        created_at (str | None): ISO timestamp of the current token.
    """

    enabled: bool
    created_at: str | None


def scim_token_status() -> ScimTokenStatus:
    """Reports whether a SCIM token exists.

    Returns:
        ScimTokenStatus: The current state.
    """
    with SessionLocal() as db:
        row = db.get(InstanceSetting, SCIM_SECTION)
        value = dict(row.value) if row is not None else {}
    return ScimTokenStatus(
        enabled=bool(value.get("token_hash")), created_at=value.get("created_at")
    )


def create_scim_token(user_id: str) -> str:
    """Creates a new SCIM token, replacing the previous one.

    Args:
        user_id (str): Administrator creating it.

    Returns:
        str: The token in plain text, to show once.
    """
    raw = f"{_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    value = {"token_hash": hash_token(raw), "created_at": datetime.now(UTC).isoformat()}
    with SessionLocal() as db:
        row = db.get(InstanceSetting, SCIM_SECTION)
        if row is None:
            db.add(InstanceSetting(key=SCIM_SECTION, value=value, updated_by=user_id))
        else:
            row.value = value
            row.updated_by = user_id
        db.commit()
    return raw


def revoke_scim_token(user_id: str) -> None:
    """Deletes the SCIM token: the directory can no longer provision accounts.

    Args:
        user_id (str): Administrator revoking it.
    """
    with SessionLocal() as db:
        row = db.get(InstanceSetting, SCIM_SECTION)
        if row is not None:
            row.value = {}
            row.updated_by = user_id
            db.commit()


def verify_scim_token(raw: str) -> bool:
    """Checks a bearer token sent by the directory.

    Args:
        raw (str): Token from the Authorization header.

    Returns:
        bool: True when it matches the current token.
    """
    if not raw.startswith(_TOKEN_PREFIX):
        return False
    with SessionLocal() as db:
        row = db.get(InstanceSetting, SCIM_SECTION)
        stored = str((row.value or {}).get("token_hash") or "") if row is not None else ""
    # [Timing Safety] Constant-time comparison so the hash cannot be guessed byte by byte
    return bool(stored) and hmac.compare_digest(stored, hash_token(raw))
