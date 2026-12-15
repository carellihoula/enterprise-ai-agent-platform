"""OpenTelemetry span exporter persisting platform business spans into Postgres.

Runs inside a ``BatchSpanProcessor`` worker thread, so it uses its own synchronous
SQLAlchemy session. Spans without the ``platform.span_kind`` attribute (for example spans
emitted by third-party auto-instrumentation) are skipped: the in-app view only shows
turns, LLM calls, and tool executions.
"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import StatusCode

from app.core.database import SessionLocal
from app.models.observability import TraceSpan
from app.services.observability.tracing import (
    ATTR_AGENT_ID,
    ATTR_SESSION_ID,
    ATTR_SPAN_KIND,
    ATTR_WORKSPACE_ID,
    CONTENT_ATTRIBUTES,
)

logger = logging.getLogger(__name__)

# [Privacy] Only these content-free attribute namespaces are persisted
_PERSISTED_PREFIXES = ("gen_ai.", "platform.")
# [Privacy] Prompts and answers exported to the customer's collector are not stored here
_DROPPED_KEYS = frozenset(
    {ATTR_WORKSPACE_ID, ATTR_SESSION_ID, ATTR_AGENT_ID, ATTR_SPAN_KIND, *CONTENT_ATTRIBUTES}
)


def span_to_row(span: ReadableSpan) -> TraceSpan | None:
    """Converts a finished OpenTelemetry span into a ``TraceSpan`` row.

    Args:
        span (ReadableSpan): Finished span from the SDK.

    Returns:
        TraceSpan | None: ORM row, or None when the span is not a platform span.
    """
    attrs = dict(span.attributes or {})
    kind = attrs.get(ATTR_SPAN_KIND)
    workspace_id = attrs.get(ATTR_WORKSPACE_ID)
    if not kind or not workspace_id or span.context is None:
        return None

    start_ns = span.start_time or 0
    end_ns = span.end_time or start_ns
    parent_id = trace.format_span_id(span.parent.span_id) if span.parent is not None else None
    stored_attrs: dict[str, Any] = {
        k: v
        for k, v in attrs.items()
        if k.startswith(_PERSISTED_PREFIXES) and k not in _DROPPED_KEYS
    }
    session_id = attrs.get(ATTR_SESSION_ID)
    agent_id = attrs.get(ATTR_AGENT_ID)
    return TraceSpan(
        span_id=trace.format_span_id(span.context.span_id),
        trace_id=trace.format_trace_id(span.context.trace_id),
        parent_span_id=parent_id,
        workspace_id=str(workspace_id),
        session_id=str(session_id) if session_id else None,
        agent_id=str(agent_id) if agent_id else None,
        kind=str(kind),
        name=span.name[:200],
        status="error" if span.status.status_code == StatusCode.ERROR else "ok",
        started_at=datetime.fromtimestamp(start_ns / 1e9, tz=UTC),
        duration_ms=max(int((end_ns - start_ns) / 1_000_000), 0),
        attributes=stored_attrs,
    )


class PostgresSpanExporter(SpanExporter):
    """Span exporter writing platform business spans to the ``trace_spans`` table."""

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Persists a batch of finished spans.

        Args:
            spans (Sequence[ReadableSpan]): Finished spans delivered by the processor.

        Returns:
            SpanExportResult: SUCCESS when the batch was written (or empty), FAILURE otherwise.
        """
        rows = [row for row in (span_to_row(s) for s in spans) if row is not None]
        if not rows:
            return SpanExportResult.SUCCESS
        db = SessionLocal()
        try:
            # [Idempotency] merge() tolerates a re-exported span instead of failing the batch
            for row in rows:
                db.merge(row)
            db.commit()
            return SpanExportResult.SUCCESS
        except Exception as exc:
            db.rollback()
            logger.error("[Telemetry] Failed to persist %d spans: %s", len(rows), exc)
            return SpanExportResult.FAILURE
        finally:
            db.close()

    def shutdown(self) -> None:
        """Releases exporter resources; the shared session factory needs no cleanup."""
        return None
