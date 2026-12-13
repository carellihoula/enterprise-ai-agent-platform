"""Relational models of agent evaluations: golden datasets, their cases, runs and results.

A dataset holds the questions an agent must answer well, with what is expected of each answer
and of the path the agent takes (tools, delegations, steps). A run sends every case to one
target (a published version or the draft) and scores each answer. Runs freeze the cases and
criteria they used, so two runs are only compared when they evaluated the same thing.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class EvalDataset(Base):
    """Golden dataset of one agent: its cases and the criteria every answer is scored on.

    Attributes:
        id (str): Primary key UUID.
        workspace_id (str): Owning workspace.
        agent_id (str): Evaluated agent.
        name (str): Dataset name.
        description (str | None): What the dataset covers.
        criteria (list[dict[str, Any]]): Criteria applied to every case (output checks,
            trajectory checks and LLM judge rubrics).
        judge (dict[str, Any] | None): Model judging the answers: ``provider_id``,
            ``provider_config_id`` and ``model_name``; None until one is chosen.
        repetitions (int): Default number of runs of each case per evaluation.
        allow_side_effect_tools (bool): Lets tools that change data run during evaluations;
            off by default, so only read-only tools run.
        revision (int): Bumped on every change to the cases or criteria.
        created_by (str | None): Creator.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last change timestamp.
    """

    __tablename__ = "eval_datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    judge: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    allow_side_effect_tools: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )


class EvalCase(Base):
    """One question of a dataset, with what its answer and trajectory must satisfy.

    Attributes:
        id (str): Primary key UUID.
        dataset_id (str): Dataset the case belongs to.
        position (int): Display order.
        input (str): Question sent to the agent.
        expected_output (str | None): Reference answer the judge compares with.
        checks (dict[str, Any]): Case expectations: ``must_contain``, ``must_not_contain``,
            ``expected_tools``, ``forbidden_tools``, ``expected_subagents`` and ``max_steps``.
        tags (list[str]): Free labels used to filter results (e.g. "regression").
        source (str | None): Where the case came from ("manual", "import", "playground",
            "trace").
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last change timestamp.
    """

    __tablename__ = "eval_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input: Mapped[str] = mapped_column(Text, nullable=False)
    expected_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    checks: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )


class EvalRun(Base):
    """One evaluation of a dataset against a target: a published version or the draft.

    Attributes:
        id (str): Primary key UUID.
        workspace_id (str): Owning workspace.
        dataset_id (str): Evaluated dataset.
        agent_id (str): Evaluated agent.
        agent_version_id (str | None): Evaluated version; None for the draft.
        version_number (int | None): Number of that version, for display.
        draft_hash (str | None): Configuration hash of the evaluated draft.
        dataset_revision (int): Dataset revision at launch.
        dataset_hash (str): Hash of the frozen cases and criteria; runs are only compared
            when it matches.
        snapshot (dict[str, Any]): Frozen ``cases`` and ``criteria`` the run used.
        judge (dict[str, Any] | None): Judge model used.
        repetitions (int): Runs of each case.
        allow_side_effect_tools (bool): Whether tools that change data could run.
        cost_limit_usd (Decimal | None): Spending cap; the run stops once reached.
        concurrency (int): Attempts run at the same time.
        status (str): ``queued``, ``running``, ``completed``, ``failed`` or ``cancelled``.
        cancel_requested (bool): Stop flag, readable from any backend instance.
        total (int): Attempts planned (cases times repetitions).
        done (int): Attempts finished.
        summary (dict[str, Any]): Aggregates computed at the end: score, pass rate, first-try
            rate, average steps, cost, latency and per-criterion pass rates.
        error (str | None): Why the run failed.
        created_by (str | None): Launching user.
        created_at (datetime): Launch timestamp.
        finished_at (datetime | None): End timestamp.
    """

    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # [No FK] Like runs and LLM calls: a version reference stays readable on its own
    agent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    draft_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dataset_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    judge: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    allow_side_effect_tools: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cost_limit_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    concurrency: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", index=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvalResult(Base):
    """One attempt of one case in a run: the answer, its trajectory and its scores.

    Attributes:
        id (str): Primary key UUID, also stored on the LLM calls of the attempt.
        run_id (str): Run the attempt belongs to.
        case_id (str): Case evaluated (from the run snapshot; the case may since be deleted).
        attempt (int): Attempt number, from 1.
        status (str): ``passed``, ``failed`` or ``error`` (the agent could not answer).
        output (str): Final answer.
        trajectory (list[dict[str, Any]]): Steps the agent took (reasoning, tool calls,
            delegations with their nested steps), in the Playground trace format.
        metrics (dict[str, Any]): Steps, tool calls, failures, delegations, blocked calls,
            LLM calls, tokens, cost and latency.
        scores (list[dict[str, Any]]): One entry per applicable criterion: ``criterion_id``,
            ``name``, ``kind``, ``passed`` and ``reason``.
        score (float): Share of applicable criteria passed, from 0 to 1.
        first_try (bool): Passed without a failed tool call or a limit reached.
        error (str | None): Why the agent could not answer.
        created_at (datetime): Timestamp.
    """

    __tablename__ = "eval_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    output: Mapped[str] = mapped_column(Text, nullable=False, default="")
    trajectory: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    scores: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    first_try: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
