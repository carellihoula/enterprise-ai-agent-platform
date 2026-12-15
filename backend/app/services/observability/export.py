"""Copy of the platform traces sent to the company's own observability tool.

The target (Langfuse, Arize Phoenix, any OTLP/HTTP receiver) is set by an administrator in
Settings > Instance, or in ``.env``. It can change while the platform runs: every backend
process re-reads the settings periodically and swaps its exporter, so no restart is needed.
Self-hosted only; on the SaaS ``export_config()`` is always disabled.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import httpx
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core.config import get_settings
from app.services.instance_settings import ExportConfig, export_config

logger = logging.getLogger(__name__)

# [Propagation Delay] Other backend processes pick up a saved change within this delay
_REFRESH_SECONDS = 30.0


def traces_url(endpoint: str) -> str:
    """Builds the OTLP/HTTP traces URL from a receiver's base URL.

    Args:
        endpoint (str): Base URL, or a full ``/v1/traces`` URL.

    Returns:
        str: URL that receives trace exports.
    """
    # [OTLP Spec] An explicit endpoint is used verbatim, so append the signal path ourselves
    url = endpoint.strip().rstrip("/")
    return url if url.endswith("/v1/traces") else f"{url}/v1/traces"


def _fingerprint(config: ExportConfig) -> tuple[Any, ...] | None:
    """Identifies an export target, to rebuild the exporter only when it changes.

    Args:
        config (ExportConfig): Export settings.

    Returns:
        tuple[Any, ...] | None: Target identity, or None when nothing is exported.
    """
    if not config.ready:
        return None
    return (traces_url(config.endpoint), tuple(sorted(config.headers.items())))


class ExportProcessor(SpanProcessor):
    """Span processor forwarding finished spans to the configured tool, swappable at runtime.

    Attributes:
        include_content (bool): Whether the current target also receives conversation content.
    """

    def __init__(self) -> None:
        """Starts with no target; ``refresh`` or ``apply`` sets one."""
        self._lock = threading.Lock()
        self._inner: BatchSpanProcessor | None = None
        self._fingerprint: tuple[Any, ...] | None = None
        self.include_content = False
        self._stop = threading.Event()
        self._poller: threading.Thread | None = None

    def apply(self, config: ExportConfig) -> None:
        """Points the export at a new target, or stops it.

        Args:
            config (ExportConfig): Settings to apply.
        """
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        fingerprint = _fingerprint(config)
        with self._lock:
            self.include_content = config.ready and config.include_content
            if fingerprint == self._fingerprint:
                return
            previous = self._inner
            self._inner = (
                BatchSpanProcessor(
                    OTLPSpanExporter(endpoint=traces_url(config.endpoint), headers=config.headers)
                )
                if fingerprint is not None
                else None
            )
            self._fingerprint = fingerprint
        if fingerprint is not None:
            logger.info("[Telemetry] Trace export to %s", traces_url(config.endpoint))
        else:
            logger.info("[Telemetry] Trace export off")
        if previous is not None:
            # [Non-Blocking] Flushing the old target may wait on the network
            threading.Thread(target=previous.shutdown, daemon=True).start()

    def refresh(self) -> None:
        """Re-reads the saved settings and applies them; keeps the current target on errors."""
        try:
            self.apply(export_config())
        except Exception as exc:
            logger.warning("[Telemetry] Could not read the trace export settings: %s", exc)

    def start_polling(self) -> None:
        """Applies the settings now, then re-reads them in the background."""
        self.refresh()
        if self._poller is not None:
            return

        def poll() -> None:
            while not self._stop.wait(_REFRESH_SECONDS):
                self.refresh()

        self._poller = threading.Thread(target=poll, name="trace-export-settings", daemon=True)
        self._poller.start()

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        """Forwards span starts to the current target.

        Args:
            span (Span): Started span.
            parent_context (Context | None, optional): Parent context. Defaults to None.
        """
        inner = self._inner
        if inner is not None:
            inner.on_start(span, parent_context)

    def on_end(self, span: ReadableSpan) -> None:
        """Forwards finished spans to the current target.

        Args:
            span (ReadableSpan): Finished span.
        """
        inner = self._inner
        if inner is not None:
            inner.on_end(span)

    def shutdown(self) -> None:
        """Stops polling and flushes the current target."""
        self._stop.set()
        with self._lock:
            inner, self._inner, self._fingerprint = self._inner, None, None
        if inner is not None:
            inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        """Sends the spans waiting in the current target's batch.

        Args:
            timeout_millis (int, optional): Maximum wait. Defaults to 30000.

        Returns:
            bool: True when the flush completed.
        """
        inner = self._inner
        return inner.force_flush(timeout_millis) if inner is not None else True


export_processor = ExportProcessor()


def send_test_trace(config: ExportConfig) -> tuple[bool, str]:
    """Sends one test trace to a target synchronously, to report the exact outcome.

    Args:
        config (ExportConfig): Target to test.

    Returns:
        tuple[bool, str]: Whether the target accepted it, and a message for the administrator.
    """
    collector = InMemorySpanExporter()
    provider = TracerProvider(
        resource=Resource.create({"service.name": get_settings().otel_service_name})
    )
    provider.add_span_processor(SimpleSpanProcessor(collector))
    span = provider.get_tracer("enterprise_ai_agent_platform").start_span(
        "Test trace from your AI platform",
        attributes={"langfuse.trace.name": "Test trace from your AI platform"},
    )
    span.end()
    body = encode_spans(collector.get_finished_spans()).SerializePartialToString()
    url = traces_url(config.endpoint)
    try:
        response = httpx.post(
            url,
            content=body,
            headers={**config.headers, "Content-Type": "application/x-protobuf"},
            timeout=10,
        )
    except httpx.HTTPError as exc:
        return False, f"Could not reach {url}: {type(exc).__name__}."
    if response.status_code in (401, 403):
        return False, f"{url} refused the credentials ({response.status_code})."
    if response.status_code >= 400:
        return False, f"{url} answered {response.status_code}: {response.text[:200]}"
    return True, f"Test trace accepted by {url}."


def content_export_on() -> bool:
    """Tells whether the current export target also receives conversation content.

    Returns:
        bool: True when content is exported.
    """
    return export_processor.include_content
