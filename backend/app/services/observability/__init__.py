"""Platform observability services: usage accounting, cost pricing, and tracing.

Exposes the telemetry context helpers used by API endpoints and the LangChain callback
that records every LLM call.
"""

from app.services.observability.context import (
    TelemetryContext,
    get_telemetry_context,
    set_telemetry_context,
    telemetry_scope,
)
from app.services.observability.providers import provider_display_name
from app.services.observability.tracing import (
    add_turn_event,
    end_span,
    error_description,
    group_span,
    mark_span_failed,
    record_tool_span,
    set_span_io,
    set_turn_io,
    start_root_span,
    start_turn_span,
)
from app.services.observability.usage_recorder import UsageRecorderCallback

__all__ = [
    "TelemetryContext",
    "UsageRecorderCallback",
    "add_turn_event",
    "end_span",
    "error_description",
    "get_telemetry_context",
    "group_span",
    "mark_span_failed",
    "provider_display_name",
    "record_tool_span",
    "set_span_io",
    "set_telemetry_context",
    "set_turn_io",
    "start_root_span",
    "start_turn_span",
    "telemetry_scope",
]
