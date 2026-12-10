"""Relational model storing the published, immutable versions of an agent.

An agent row is its editable draft. Publishing freezes the draft into an ``AgentVersion``: a
complete snapshot of the configuration, with the skills it uses copied in and its sub-agents
pinned to a version. Chat traffic runs the agent's active version, never the draft.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class AgentVersion(Base):
    """Immutable snapshot of an agent configuration, created when the draft is published.

    Attributes:
        id (str): Primary key UUID, the stable reference stored by runs and LLM calls.
        agent_id (str): Agent the version belongs to.
        workspace_id (str): Owning workspace, for tenant-scoped queries.
        number (int): Human-facing number, unique per agent and assigned in publish order.
        note (str | None): Optional release note written by the publisher.
        snapshot (dict[str, Any]): Frozen configuration: ``config`` (agent fields, skill and
            sub-agent ids), ``skills`` (copied skill contents) and ``subagents`` (pins).
        config_hash (str): SHA-256 of ``snapshot["config"]``, compared with the draft to tell
            whether it has unpublished changes.
        content_hash (str): SHA-256 of the whole snapshot, proving that two versions (or two
            instances) run exactly the same thing.
        created_by (str | None): Publishing user.
        created_at (datetime): Publication timestamp.
    """

    __tablename__ = "agent_versions"
    __table_args__ = (
        UniqueConstraint("agent_id", "number", name="uq_agent_versions_agent_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    agent_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
