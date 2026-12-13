"""Relational database entity models for platform observability and usage accounting.

This module defines the two persistence layers of the observability stack:

* ``LlmCall`` is the billing-grade source of truth for token usage and cost. Rows are
  written explicitly by the usage recorder and never derived from the telemetry pipeline,
  so sampling or exporter back-pressure can never lose accounting data.
* ``TraceSpan`` is the operational trace store fed by an OpenTelemetry span exporter. It
  powers the in-app waterfall and bottleneck analysis and may be pruned by retention jobs.
* ``ModelPrice`` holds per-workspace token prices defined by users in the UI; no price is
  hardcoded, so calls on models without a configured price are recorded as unpriced.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid


class LlmCall(Base):
    """SQLAlchemy ORM model recording a single LLM invocation with usage, cost, and latency.

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning Workspace UUID used for strict tenant isolation.
        user_id (str | None): User who triggered the call, if any.
        agent_id (str | None): Agent executing the call, if any.
        agent_version_id (str | None): Published agent version executing the call; None for
            draft runs and calls made outside an agent.
        eval_result_id (str | None): Evaluation attempt the call was made for; None for
            regular traffic.
        session_id (str | None): Conversation session the call belongs to, if any.
        trace_id (str | None): OpenTelemetry trace identifier (32 hex chars) of the turn.
        span_id (str | None): OpenTelemetry span identifier (16 hex chars) of this call.
        kind (str): Call purpose (``chat``, ``memory_maintenance``, ...).
        provider_id (str): Provider adapter identifier (``openai``, ``anthropic``, ``custom``...).
        provider_config_id (str | None): UUID of the workspace provider configuration used,
            the stable key for prices and grouping; None when keys came from the environment.
        provider_name (str | None): Provider display name at call time (custom name for custom
            providers), kept so history stays readable after the configuration is deleted.
        model (str): Model identifier as sent to the provider.
        status (str): Outcome (``ok`` or ``error``).
        error_type (str | None): Exception class name when the call failed.
        input_tokens (int): Total prompt tokens, including cached tokens.
        output_tokens (int): Completion tokens, including reasoning tokens.
        cached_input_tokens (int): Prompt tokens served from the provider cache.
        cache_write_tokens (int): Prompt tokens written to the provider cache.
        reasoning_tokens (int): Reasoning/thinking tokens included in ``output_tokens``.
        usage_estimated (bool): True when the provider returned no usage and counts were estimated.
        cost_usd (Decimal | None): Cost frozen at write time; None when the model has no known price.
        pricing_version (str | None): Version of the price catalog used to compute ``cost_usd``.
        latency_ms (int): Wall-clock duration of the call in milliseconds.
        ttft_ms (int | None): Time to first streamed token in milliseconds, if streamed.
        started_at (datetime): Timestamp when the call started.
    """

    __tablename__ = "llm_calls"
    __table_args__ = (
        # [Query Shape] Every dashboard query filters by workspace and time range first
        Index("ix_llm_calls_workspace_started", "workspace_id", "started_at"),
        Index("ix_llm_calls_workspace_agent_started", "workspace_id", "agent_id", "started_at"),
        # [Query Shape] Per-user and per-group dashboards filter on user within a workspace
        Index("ix_llm_calls_workspace_user_started", "workspace_id", "user_id", "started_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    # [Accounting] SET NULL keeps usage history intact when users, agents or sessions are deleted
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    # [Stable Key] No FK: usage history must outlive a deleted agent and its versions
    agent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    # [Evaluations] Calls made while evaluating an agent, kept out of its version usage
    eval_result_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("conversation_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    trace_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    span_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False, default="chat")
    provider_id: Mapped[str] = mapped_column(String(100), nullable=False)
    # [Stable Key] No FK: the id must survive deletion of the configuration for grouping
    provider_config_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    provider_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ok")
    error_type: Mapped[str | None] = mapped_column(String(200), nullable=True)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cached_input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reasoning_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    usage_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    pricing_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ttft_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=current_utc_time
    )


class TraceSpan(Base):
    """SQLAlchemy ORM model storing a platform business span exported by OpenTelemetry.

    Attributes:
        span_id (str): OpenTelemetry span identifier (16 hex chars), primary key.
        trace_id (str): OpenTelemetry trace identifier (32 hex chars).
        parent_span_id (str | None): Parent span identifier, None for the turn root span.
        workspace_id (str): Owning Workspace UUID used for strict tenant isolation.
        session_id (str | None): Conversation session the span belongs to, if any.
        agent_id (str | None): Agent executing the span, if any.
        kind (str): Span category (``turn``, ``llm``, ``tool``).
        name (str): Human-readable span name (model or tool name).
        status (str): Outcome (``ok`` or ``error``).
        started_at (datetime): Span start timestamp.
        duration_ms (int): Span duration in milliseconds.
        attributes (dict[str, Any]): Whitelisted, content-free span attributes.
    """

    __tablename__ = "trace_spans"
    __table_args__ = (
        Index("ix_trace_spans_workspace_started", "workspace_id", "started_at"),
        Index("ix_trace_spans_workspace_kind_started", "workspace_id", "kind", "started_at"),
    )

    span_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    parent_span_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    # [Loose Coupling] Plain columns without FKs: spans are exported asynchronously and may
    # arrive after a session or agent was deleted, which must not fail the export batch
    session_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ok")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class ModelPrice(Base):
    """SQLAlchemy ORM model storing a user-defined token price for one provider model.

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning Workspace UUID; prices never apply across workspaces.
        provider_config_id (str | None): Workspace provider configuration the price applies to;
            None for providers used without a configuration (environment keys).
        provider_id (str): Lower-cased provider adapter identifier, used to match calls when
            no configuration is involved.
        model (str): Normalized model identifier (see ``normalize_model_name``).
        input_per_mtok (Decimal): USD price per million uncached prompt tokens.
        output_per_mtok (Decimal): USD price per million completion tokens.
        cache_read_per_mtok (Decimal | None): USD price per million cached prompt tokens;
            None bills cached tokens at the input price.
        cache_write_per_mtok (Decimal | None): USD price per million cache-write tokens;
            None bills them at the input price.
        version (int): Incremented on every price change and recorded on priced calls.
        updated_by (str | None): User who last changed the price.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last modification timestamp.
    """

    __tablename__ = "model_prices"
    __table_args__ = (
        # [Uniqueness] One price per configured provider model, and one per unconfigured
        # provider model; partial indexes because NULLs never collide in a unique constraint
        Index(
            "uq_model_price_config_model",
            "workspace_id",
            "provider_config_id",
            "model",
            unique=True,
            postgresql_where=text("provider_config_id IS NOT NULL"),
            sqlite_where=text("provider_config_id IS NOT NULL"),
        ),
        Index(
            "uq_model_price_provider_model",
            "workspace_id",
            "provider_id",
            "model",
            unique=True,
            postgresql_where=text("provider_config_id IS NULL"),
            sqlite_where=text("provider_config_id IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # [Lifecycle] Deleting a provider configuration deletes its prices; frozen costs remain
    provider_config_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("workspace_provider_configs.id", ondelete="CASCADE"),
        nullable=True,
    )
    provider_id: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    input_per_mtok: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    output_per_mtok: Mapped[Decimal] = mapped_column(Numeric(14, 6), nullable=False)
    cache_read_per_mtok: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    cache_write_per_mtok: Mapped[Decimal | None] = mapped_column(Numeric(14, 6), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )
