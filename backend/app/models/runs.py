"""Durable agent runs: one row per chat turn executed by an agent, with its event log.

A run executes in the background, independently of the HTTP connection that started it. Its
events (tokens, tool steps, errors) are stored in order, so a client can reconnect and replay
them, and any backend instance can follow, stop or resume it.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class AgentRun(Base):
    """One agent run (a chat turn executed in the background).

    Attributes:
        id (str): Run UUID.
        workspace_id (str): Owning workspace UUID.
        user_id (str | None): User who started the run; only they can follow or stop it.
        session_id (str | None): Conversation the run belongs to.
        agent_id (str | None): Executing agent.
        agent_version_id (str | None): Published version that ran; None for a draft run.
        status (str): ``running``, ``completed``, ``failed``, ``cancelled`` or ``timed_out``.
        cancel_requested (bool): Set to stop the run from any backend instance.
        error (str | None): Failure message.
        last_seq (int): Number of the last stored event.
        created_at (datetime): Start time.
        finished_at (datetime | None): End time.
    """

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("conversation_sessions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    # [Stable Key] No FK: run history must outlive a deleted agent and its versions
    agent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="running", index=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentRunEvent(Base):
    """One event of a run, as streamed to the client.

    Attributes:
        id (int): Row id.
        run_id (str): Run UUID.
        seq (int): Position in the run, from 1; clients resume after a given number.
        payload (dict[str, Any]): Event sent to the client (tokens, tool event or error).
        created_at (datetime): Time the event was stored.
    """

    __tablename__ = "agent_run_events"
    __table_args__ = (Index("ix_agent_run_events_run_seq", "run_id", "seq", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)


class ToolApproval(Base):
    """A tool call waiting for, or decided by, a human.

    Stored so that any backend instance can record the decision, whichever instance runs the
    agent.

    Attributes:
        id (str): Approval UUID, shown to the client.
        workspace_id (str | None): Workspace of the run.
        user_id (str | None): User of the run, the only one allowed to decide.
        tool_name (str): Tool awaiting the decision.
        arguments (dict[str, Any]): Proposed arguments.
        reason (str): Why the policy asks for approval.
        status (str): ``pending``, ``approve``, ``reject`` or ``expired``.
        created_at (datetime): Request time.
        decided_at (datetime | None): Decision time.
    """

    __tablename__ = "tool_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(200), nullable=False)
    arguments: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
