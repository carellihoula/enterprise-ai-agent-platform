"""Relational models of workflows: agent chains drawn on a canvas, and their runs.

A workflow is a graph saved as drawn in the editor: a start node, agent steps and an end node,
linked one after the other. A run freezes the chain it executes at launch, so editing the
workflow while it runs changes nothing, and keeps the input, output and status of every step.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class Workflow(Base):
    """A chain of agent steps, stored as the graph drawn in the editor.

    Attributes:
        id (str): Primary key UUID.
        workspace_id (str): Owning workspace.
        name (str): Workflow name.
        description (str | None): What the workflow does.
        graph (dict[str, Any]): React Flow graph: ``nodes`` (start, agent and end nodes with
            their position and settings) and ``edges``.
        created_by (str | None): Creator.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last change timestamp.
    """

    __tablename__ = "workflows"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    graph: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )


class WorkflowRun(Base):
    """One execution of a workflow on an input.

    Attributes:
        id (str): Primary key UUID.
        workspace_id (str): Owning workspace.
        workflow_id (str): Executed workflow.
        status (str): ``queued``, ``running``, ``completed``, ``failed`` or ``cancelled``.
        input (str): Text the run started from.
        steps (list[dict[str, Any]]): Frozen chain with each step's result: ``node_id``,
            ``agent_id``, ``agent_name``, ``prompt``, ``status``, ``output``, ``error``,
            ``latency_ms``.
        output (str | None): Answer of the last step.
        error (str | None): Why the run failed.
        cancel_requested (bool): Stop flag, readable from any backend instance.
        created_by (str | None): Launching user; the agents run with their access.
        created_at (datetime): Launch timestamp.
        finished_at (datetime | None): End timestamp.
    """

    __tablename__ = "workflow_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", index=True)
    input: Mapped[str] = mapped_column(Text, nullable=False)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
