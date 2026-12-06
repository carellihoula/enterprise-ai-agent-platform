"""Instance-wide settings edited by the instance administrator (self-hosted deployments).

Settings such as enterprise sign-in (OIDC) or the email server are stored here so an
administrator can change them from the app instead of editing ``.env``. Secret values are
encrypted with the instance key before being stored.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time


class InstanceSetting(Base):
    """One section of instance settings.

    Attributes:
        key (str): Section name (``sso``, ``smtp``).
        value (dict[str, Any]): Section values; secrets are encrypted.
        updated_by (str | None): Administrator who last changed it.
        updated_at (datetime): Last change.
    """

    __tablename__ = "instance_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    updated_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )
