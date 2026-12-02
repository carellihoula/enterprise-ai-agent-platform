"""Helpers creating platform business spans with consistent, content-free attributes.

Attribute names follow the OpenTelemetry GenAI semantic conventions (``gen_ai.*``) so
Langfuse, Phoenix and other GenAI-aware backends render spans as LLM generations and tool
calls. Tenant identifiers live under ``platform.*``; ``session.id`` and ``user.id`` are
also set because several backends group traces by them.
"""

import time
from typing import Any

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from app.core.observability import get_tracer
from app.services.observability.context import TelemetryContext

# [Contract] The Postgres exporter only persists spans carrying this attribute
ATTR_SPAN_KIND = "platform.span_kind"
ATTR_WORKSPACE_ID = "platform.workspace_id"
ATTR_SESSION_ID = "platform.session_id"
ATTR_AGENT_ID = "platform.agent_id"
ATTR_USER_ID = "platform.user_id"


def tenant_attributes(ctx: TelemetryContext) -> dict[str, Any]:
    """Builds the tenant attribute set attached to every platform span.

    Args:
        ctx (TelemetryContext): Active telemetry context.

    Returns:
        dict[str, Any]: Span attributes without None values.
    """
    attrs: dict[str, Any] = {
        ATTR_WORKSPACE_ID: ctx.workspace_id,
        ATTR_SESSION_ID: ctx.session_id,
        ATTR_AGENT_ID: ctx.agent_id,
        ATTR_USER_ID: ctx.user_id,
        "session.id": ctx.session_id,
        "user.id": ctx.user_id,
    }
    return {k: v for k, v in attrs.items() if v is not None}


def start_turn_span(ctx: TelemetryContext, agent_name: str | None) -> tuple[Span, Context]:
    """Starts the root span of a chat turn without attaching it to the current context.

    The span is attached explicitly (via the returned context) instead of with
    ``start_as_current_span`` because streaming turns span many generator yields.

    Args:
        ctx (TelemetryContext): Telemetry context of the turn.
        agent_name (str | None): Display name of the executing agent, if any.

    Returns:
        tuple[Span, Context]: The root span and an OpenTelemetry context containing it.
    """
    name = f"invoke_agent {agent_name}" if agent_name else "invoke_agent"
    span = get_tracer().start_span(
        name,
        kind=SpanKind.INTERNAL,
        attributes={
            **tenant_attributes(ctx),
            ATTR_SPAN_KIND: "turn",
            "gen_ai.operation.name": "invoke_agent",
            **({"gen_ai.agent.name": agent_name} if agent_name else {}),
        },
    )
    return span, trace.set_span_in_context(span)


def end_span(span: Span, error: BaseException | None = None) -> None:
    """Ends a span, marking it as failed when an error is provided.

    Args:
        span (Span): Span to end.
        error (BaseException | None, optional): Failure cause. Defaults to None.
    """
    if error is not None:
        span.set_status(Status(StatusCode.ERROR, type(error).__name__))
        span.record_exception(error)
    span.end()


def record_tool_span(
    ctx: TelemetryContext | None,
    tool_name: str,
    latency_ms: int | float | None,
    ok: bool,
) -> None:
    """Records a completed tool execution as a span back-dated to its start time.

    Tool events only report completion with a measured latency, so the span is created
    after the fact with explicit start and end timestamps.

    Args:
        ctx (TelemetryContext | None): Active telemetry context; no-op when None.
        tool_name (str): Executed tool name.
        latency_ms (int | float | None): Measured execution duration in milliseconds.
        ok (bool): Whether the tool succeeded.
    """
    if ctx is None:
        return
    end_ns = time.time_ns()
    start_ns = end_ns - int(float(latency_ms or 0) * 1_000_000)
    span = get_tracer().start_span(
        f"execute_tool {tool_name}",
        context=ctx.otel_parent,
        kind=SpanKind.INTERNAL,
        start_time=start_ns,
        attributes={
            **tenant_attributes(ctx),
            ATTR_SPAN_KIND: "tool",
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": tool_name,
        },
    )
    if not ok:
        span.set_status(Status(StatusCode.ERROR, "tool_failed"))
    span.end(end_time=end_ns)


def format_span_ids(span: Span) -> tuple[str | None, str | None]:
    """Extracts hex trace and span identifiers from a span.

    Args:
        span (Span): Recording or no-op span.

    Returns:
        tuple[str | None, str | None]: ``(trace_id, span_id)`` in hex, or ``(None, None)``
        for no-op spans when telemetry is disabled.
    """
    span_ctx = span.get_span_context()
    if not span_ctx.is_valid:
        return None, None
    return trace.format_trace_id(span_ctx.trace_id), trace.format_span_id(span_ctx.span_id)
