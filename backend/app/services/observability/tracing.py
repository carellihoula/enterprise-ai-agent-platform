"""Helpers creating platform business spans with consistent attributes.

Attribute names follow the OpenTelemetry GenAI semantic conventions (``gen_ai.*``) so
Langfuse, Phoenix and other GenAI-aware backends render spans as LLM generations and tool
calls. Tenant identifiers live under ``platform.*``; ``session.id`` and ``user.id`` are
also set because several backends group traces by them.

Spans carry no conversation content unless the export to the company's own tool is on with
content included (Settings > Instance, self-hosted only). Content attributes (``CONTENT_ATTRIBUTES``) are never stored by the
in-app exporter.
"""

import json
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from app.core.observability import get_tracer
from app.engine.policies import redact_sensitive_data
from app.services.observability.context import (
    TelemetryContext,
    get_telemetry_context,
    telemetry_scope,
)
from app.services.observability.export import content_export_on

# [Contract] The Postgres exporter only persists spans carrying this attribute
ATTR_SPAN_KIND = "platform.span_kind"
ATTR_WORKSPACE_ID = "platform.workspace_id"
ATTR_SESSION_ID = "platform.session_id"
ATTR_AGENT_ID = "platform.agent_id"
ATTR_USER_ID = "platform.user_id"

# [Privacy] Conversation content: exported to the customer's collector only, never persisted
ATTR_INPUT_MESSAGES = "gen_ai.input.messages"
ATTR_OUTPUT_MESSAGES = "gen_ai.output.messages"
ATTR_TOOL_ARGUMENTS = "gen_ai.tool.call.arguments"
ATTR_TOOL_RESULT = "gen_ai.tool.call.result"
# [Arize Phoenix] OpenInference names of the same content, which Phoenix renders
_OPENINFERENCE_CONTENT = {
    ATTR_INPUT_MESSAGES: "input.value",
    ATTR_TOOL_ARGUMENTS: "input.value",
    ATTR_OUTPUT_MESSAGES: "output.value",
    ATTR_TOOL_RESULT: "output.value",
}
CONTENT_ATTRIBUTES = frozenset(
    {
        ATTR_INPUT_MESSAGES,
        ATTR_OUTPUT_MESSAGES,
        ATTR_TOOL_ARGUMENTS,
        ATTR_TOOL_RESULT,
        "input.value",
        "output.value",
    }
)
ATTR_OPENINFERENCE_KIND = "openinference.span.kind"

# [Payload Size] Collectors reject huge spans; long documents in a prompt are cut
_MAX_TEXT_CHARS = 16_000
# [Readability] Error descriptions are a headline; the full stack trace is the span event
_MAX_ERROR_CHARS = 500
_MAX_ATTRIBUTE_CHARS = 64_000
# [Streaming] Streamed answers arrive as chunk types (``AIMessageChunk``), not ``ai``
_ROLES = {
    "human": "user",
    "HumanMessageChunk": "user",
    "ai": "assistant",
    "AIMessageChunk": "assistant",
    "system": "system",
    "SystemMessageChunk": "system",
    "tool": "tool",
    "ToolMessageChunk": "tool",
}


def set_content(span: Span, key: str, value: str) -> None:
    """Sets a content attribute under its GenAI and its OpenInference (Phoenix) names.

    Args:
        span (Span): Span receiving the content.
        key (str): GenAI attribute (one of ``CONTENT_ATTRIBUTES``).
        value (str): Serialized, already cleaned content.
    """
    span.set_attribute(key, value)
    openinference_key = _OPENINFERENCE_CONTENT[key]
    span.set_attribute(openinference_key, value)
    if key in (ATTR_INPUT_MESSAGES, ATTR_OUTPUT_MESSAGES):
        # [Phoenix] Shows the messages as structured JSON instead of one long string
        span.set_attribute(f"{openinference_key.split('.')[0]}.mime_type", "application/json")


def content_export_enabled() -> bool:
    """Tells whether conversation content goes to the company's own observability tool.

    Returns:
        bool: True when the export is on with "Include prompts and answers" (self-hosted only).
    """
    return content_export_on()


def _clean_text(text: Any) -> str:
    """Masks secrets and emails in exported text and cuts it to a bounded size.

    Args:
        text (Any): Text or value to export.

    Returns:
        str: Redacted, truncated text.
    """
    raw = text if isinstance(text, str) else json.dumps(text, default=str, ensure_ascii=False)
    if len(raw) > _MAX_TEXT_CHARS:
        raw = f"{raw[:_MAX_TEXT_CHARS]}... [truncated, {len(raw)} characters]"
    return redact_sensitive_data(raw)


def _text_parts(content: Any) -> list[dict[str, Any]]:
    """Converts LangChain message content into GenAI text parts.

    Args:
        content (Any): String or list of content blocks.

    Returns:
        list[dict[str, Any]]: Text parts; images and files are replaced by a marker.
    """
    if isinstance(content, str):
        return [{"type": "text", "content": _clean_text(content)}] if content else []
    parts: list[dict[str, Any]] = []
    for block in content if isinstance(content, list) else []:
        if isinstance(block, str):
            parts.append({"type": "text", "content": _clean_text(block)})
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append({"type": "text", "content": _clean_text(block.get("text", ""))})
        elif isinstance(block, dict) and block.get("type") not in ("thinking", "reasoning"):
            # [Privacy] Binary attachments are not exported, only their presence
            parts.append({"type": "text", "content": f"[{block.get('type', 'attachment')}]"})
    return parts


def message_to_genai(message: Any) -> dict[str, Any]:
    """Converts a LangChain message into the GenAI semantic-convention message shape.

    Args:
        message (Any): LangChain ``BaseMessage``.

    Returns:
        dict[str, Any]: ``{"role": ..., "parts": [...]}``.
    """
    role = _ROLES.get(getattr(message, "type", ""), "user")
    if role == "tool":
        return {
            "role": "tool",
            "parts": [
                {
                    "type": "tool_call_response",
                    "id": getattr(message, "tool_call_id", None),
                    "response": _clean_text(getattr(message, "content", "")),
                }
            ],
        }
    parts = _text_parts(getattr(message, "content", ""))
    for call in getattr(message, "tool_calls", None) or []:
        parts.append(
            {
                "type": "tool_call",
                "id": call.get("id"),
                "name": call.get("name"),
                "arguments": _clean_text(call.get("args") or {}),
            }
        )
    return {"role": role, "parts": parts}


def messages_attribute(messages: Sequence[Any]) -> str:
    """Serializes messages for ``gen_ai.input.messages`` or ``gen_ai.output.messages``.

    Args:
        messages (Sequence[Any]): LangChain messages, or ready GenAI message dicts.

    Returns:
        str: JSON array, oldest messages dropped first when it is too large.
    """
    converted = [m if isinstance(m, dict) else message_to_genai(m) for m in messages]
    encoded = json.dumps(converted, ensure_ascii=False)
    # [Payload Size] Keep the latest turns: they explain the call better than old history
    while len(encoded) > _MAX_ATTRIBUTE_CHARS and len(converted) > 1:
        converted = converted[1:]
        encoded = json.dumps(converted, ensure_ascii=False)
    return encoded[:_MAX_ATTRIBUTE_CHARS]


def text_message(role: str, text: str) -> dict[str, Any]:
    """Builds a single-text GenAI message.

    Args:
        role (str): ``user`` or ``assistant``.
        text (str): Message text.

    Returns:
        dict[str, Any]: GenAI message dict.
    """
    return {"role": role, "parts": [{"type": "text", "content": _clean_text(text)}]}


def set_turn_io(span: Span, user_text: str | None = None, answer: str | None = None) -> None:
    """Attaches the question and the answer of a turn to its root span, when exported.

    Args:
        span (Span): Root span of the turn.
        user_text (str | None, optional): Latest user message. Defaults to None.
        answer (str | None, optional): Final answer of the agent. Defaults to None.
    """
    if not content_export_enabled() or not span.is_recording():
        return
    if user_text:
        set_content(
            span, ATTR_INPUT_MESSAGES, messages_attribute([text_message("user", user_text)])
        )
    if answer:
        set_content(
            span, ATTR_OUTPUT_MESSAGES, messages_attribute([text_message("assistant", answer)])
        )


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
        "gen_ai.conversation.id": ctx.session_id,
        "gen_ai.agent.id": ctx.agent_id,
        "gen_ai.agent.version": ctx.agent_version_id,
        "platform.agent_version_id": ctx.agent_version_id,
    }
    return {k: v for k, v in attrs.items() if v is not None}


def start_turn_span(
    ctx: TelemetryContext, agent_name: str | None, user_text: str | None = None
) -> tuple[Span, Context]:
    """Starts the root span of a chat turn without attaching it to the current context.

    The span is attached explicitly (via the returned context) instead of with
    ``start_as_current_span`` because streaming turns span many generator yields.

    Args:
        ctx (TelemetryContext): Telemetry context of the turn.
        agent_name (str | None): Display name of the executing agent, if any.
        user_text (str | None, optional): Latest user message, exported only when content
            export is on. Defaults to None.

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
            ATTR_OPENINFERENCE_KIND: "AGENT",
            **({"gen_ai.agent.name": agent_name} if agent_name else {}),
            # [Langfuse] Trace name and filterable tags: the agent and what started the call
            "langfuse.trace.name": agent_name or "Chat",
            "langfuse.trace.tags": [t for t in (agent_name, ctx.kind) if t],
            **({"langfuse.version": ctx.agent_version_id} if ctx.agent_version_id else {}),
        },
    )
    set_turn_io(span, user_text=user_text)
    return span, trace.set_span_in_context(span)


def error_description(error: BaseException) -> str:
    """Builds the one-line error shown on a failed span: exception type and message.

    Args:
        error (BaseException): Failure cause.

    Returns:
        str: ``Type: message``, redacted and truncated, or the type alone without a message.
    """
    message = " ".join(str(error).split())
    if not message:
        return type(error).__name__
    text = redact_sensitive_data(f"{type(error).__name__}: {message}")
    return text if len(text) <= _MAX_ERROR_CHARS else f"{text[:_MAX_ERROR_CHARS]}..."


def end_span(span: Span, error: BaseException | None = None) -> None:
    """Ends a span: OK on success, failed with the error message otherwise.

    Args:
        span (Span): Span to end.
        error (BaseException | None, optional): Failure cause. Defaults to None.
    """
    if error is not None:
        span.set_status(Status(StatusCode.ERROR, error_description(error)))
        span.record_exception(error)
    else:
        # [Keep Failures] The SDK lets OK replace an error a step set earlier; read it first
        current: Status | None = getattr(span, "status", None)
        if current is None or current.status_code != StatusCode.ERROR:
            # [Tool Display] Phoenix shows "Unset" for spans that never say they succeeded
            span.set_status(Status(StatusCode.OK))
    span.end()


@contextmanager
def group_span(
    name: str,
    span_kind: str,
    openinference_kind: str,
    attributes: dict[str, Any] | None = None,
) -> Iterator[Span | None]:
    """Opens a span under the current one that the LLM and tool spans started inside nest under.

    Used for sub-agents, workflow steps and the judge of an evaluation, so the export tool
    shows them as one step of the trace instead of a flat list of calls.

    Args:
        name (str): Span name.
        span_kind (str): In-app span kind (``agent``, ``judge``...).
        openinference_kind (str): OpenInference kind (``AGENT``, ``EVALUATOR``...).
        attributes (dict[str, Any] | None, optional): Extra attributes. Defaults to None.

    Yields:
        Span | None: The open span, or None outside an instrumented scope.
    """
    ctx = get_telemetry_context()
    if ctx is None:
        yield None
        return
    span = get_tracer().start_span(
        name,
        context=ctx.otel_parent,
        kind=SpanKind.INTERNAL,
        attributes={
            **tenant_attributes(ctx),
            ATTR_SPAN_KIND: span_kind,
            ATTR_OPENINFERENCE_KIND: openinference_kind,
            **(attributes or {}),
        },
    )
    error: BaseException | None = None
    try:
        with telemetry_scope(otel_parent=trace.set_span_in_context(span)):
            yield span
    except BaseException as exc:
        error = exc
        raise
    finally:
        end_span(span, error)


def start_root_span(
    name: str,
    workspace_id: str,
    span_kind: str,
    openinference_kind: str,
    attributes: dict[str, Any] | None = None,
) -> tuple[Span, Context]:
    """Starts the root span of a background job (workflow run, evaluation attempt).

    Args:
        name (str): Span name, also the Langfuse trace name.
        workspace_id (str): Owning workspace, so the in-app view keeps it in its tenant.
        span_kind (str): In-app span kind.
        openinference_kind (str): OpenInference kind.
        attributes (dict[str, Any] | None, optional): Extra attributes. Defaults to None.

    Returns:
        tuple[Span, Context]: The span and a context to pass as parent to the job's steps.
    """
    span = get_tracer().start_span(
        name,
        context=Context(),
        kind=SpanKind.INTERNAL,
        attributes={
            ATTR_WORKSPACE_ID: workspace_id,
            ATTR_SPAN_KIND: span_kind,
            ATTR_OPENINFERENCE_KIND: openinference_kind,
            "langfuse.trace.name": name,
            **(attributes or {}),
        },
    )
    return span, trace.set_span_in_context(span)


def set_span_io(
    span: Span | None, input_text: str | None = None, output_text: str | None = None
) -> None:
    """Sets the plain-text input and output of a grouping span when content export is on.

    Args:
        span (Span | None): Target span; ignored when None.
        input_text (str | None, optional): Input. Defaults to None.
        output_text (str | None, optional): Output. Defaults to None.
    """
    if span is None or not content_export_enabled() or not span.is_recording():
        return
    if input_text:
        set_content(
            span, ATTR_INPUT_MESSAGES, messages_attribute([text_message("user", input_text)])
        )
    if output_text:
        set_content(
            span, ATTR_OUTPUT_MESSAGES, messages_attribute([text_message("assistant", output_text)])
        )


def mark_span_failed(span: Span | None, description: str) -> None:
    """Marks a grouping span as failed when its step handled the error itself.

    Args:
        span (Span | None): Span to mark; ignored when None.
        description (str): One-line failure reason.
    """
    if span is not None and span.is_recording():
        span.set_status(Status(StatusCode.ERROR, description))


def add_turn_event(name: str, attributes: dict[str, Any] | None = None) -> None:
    """Adds a timestamped event (approval, policy block) to the span of the current step.

    Args:
        name (str): Event name, e.g. ``approval.requested``.
        attributes (dict[str, Any] | None, optional): Event attributes; None values are
            dropped. Defaults to None.
    """
    ctx = get_telemetry_context()
    if ctx is None or ctx.otel_parent is None:
        return
    span = trace.get_current_span(ctx.otel_parent)
    if span.is_recording():
        span.add_event(name, {k: v for k, v in (attributes or {}).items() if v is not None})


def record_tool_span(
    ctx: TelemetryContext | None,
    tool_name: str,
    latency_ms: int | float | None,
    ok: bool,
    arguments: Any = None,
    output: Any = None,
    error: str | None = None,
) -> None:
    """Records a completed tool execution as a span back-dated to its start time.

    Tool events only report completion with a measured latency, so the span is created
    after the fact with explicit start and end timestamps.

    Args:
        ctx (TelemetryContext | None): Active telemetry context; no-op when None.
        tool_name (str): Executed tool name.
        latency_ms (int | float | None): Measured execution duration in milliseconds.
        ok (bool): Whether the tool succeeded.
        arguments (Any, optional): Call arguments, exported only when content export is on.
            Defaults to None.
        output (Any, optional): Tool result, exported only when content export is on.
            Defaults to None.
        error (str | None, optional): Error message of a failed call. Defaults to None.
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
            ATTR_OPENINFERENCE_KIND: "TOOL",
            "tool.name": tool_name,
        },
    )
    if content_export_enabled() and span.is_recording():
        if arguments is not None:
            set_content(span, ATTR_TOOL_ARGUMENTS, _clean_text(arguments))
        if output is not None:
            set_content(span, ATTR_TOOL_RESULT, _clean_text(output))
    if ok:
        span.set_status(Status(StatusCode.OK))
    else:
        # [Privacy] A tool error can quote the user's data: its text follows the content switch
        detail = _clean_text(error)[:_MAX_ERROR_CHARS] if error and content_export_enabled() else ""
        span.set_status(Status(StatusCode.ERROR, detail or "tool_failed"))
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
