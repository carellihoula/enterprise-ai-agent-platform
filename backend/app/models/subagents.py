"""Relational model linking agents to the sub-agents they may delegate tasks to.

A sub-agent is an agent of kind ``subagent``: it is never chatted with directly. A chat agent
delegates a self-contained task to it, the sub-agent runs with a fresh context (only that task),
returns its result and stops.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class AgentSubagent(Base):
    """Links a chat agent to a sub-agent it may delegate to.

    Attributes:
        id (str): Primary key UUID string identifier.
        agent_id (str): Delegating chat agent UUID.
        subagent_id (str): Sub-agent UUID (an agent of kind ``subagent``).
        created_at (datetime): Timestamp when the sub-agent was attached.
    """

    __tablename__ = "agent_subagents"
    __table_args__ = (
        UniqueConstraint("agent_id", "subagent_id", name="uq_agent_subagents_agent_subagent"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    agent_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agents.id", ondelete="CASCADE", name="agent_subagents_agent_id_fkey"),
        nullable=False,
        index=True,
    )
    subagent_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agents.id", ondelete="CASCADE", name="agent_subagents_subagent_id_fkey"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
