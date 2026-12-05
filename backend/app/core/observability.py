"""OpenTelemetry tracer provider bootstrap for the platform.

OpenTelemetry is the tracing backbone: every chat turn, LLM call, and tool execution is a
span. Spans fan out in-process to:

* the ``PostgresSpanExporter`` (always on), which feeds the in-app trace view, and
* an optional OTLP/HTTP exporter, which forwards to a collector for Langfuse, Phoenix,
  Jaeger, or any OTLP-compatible backend chosen by self-hosted operators.

Usage and cost accounting deliberately does not depend on this pipeline; see
``app.models.observability.LlmCall``.
"""

import logging

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TRACER_NAME = "enterprise_ai_agent_platform"

_provider: TracerProvider | None = None


def _parse_otlp_headers(raw: str | None) -> dict[str, str]:
    """Parses OTLP headers in the standard ``key=value,key2=value2`` format.

    Args:
        raw (str | None): Raw header string from configuration.

    Returns:
        dict[str, str]: Parsed header mapping; malformed pairs are ignored.
    """
    headers: dict[str, str] = {}
    for pair in (raw or "").split(","):
        key, sep, value = pair.partition("=")
        if sep and key.strip():
            headers[key.strip()] = value.strip()
    return headers


def _build_otlp_processor(endpoint: str, raw_headers: str | None) -> SpanProcessor:
    """Builds a batching processor that forwards spans to an OTLP/HTTP collector.

    Args:
        endpoint (str): Collector base URL or full ``/v1/traces`` URL.
        raw_headers (str | None): Optional ``key=value`` comma-separated headers.

    Returns:
        SpanProcessor: Batch processor wrapping the OTLP exporter.
    """
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    # [OTLP Spec] An explicit endpoint is used verbatim, so append the signal path ourselves
    url = endpoint.rstrip("/")
    if not url.endswith("/v1/traces"):
        url = f"{url}/v1/traces"
    return BatchSpanProcessor(
        OTLPSpanExporter(endpoint=url, headers=_parse_otlp_headers(raw_headers))
    )


def setup_telemetry() -> TracerProvider | None:
    """Initializes the process-wide tracer provider and its span processors.

    Safe to call multiple times; only the first call configures the provider.

    Returns:
        TracerProvider | None: The configured provider, or None when telemetry is disabled.
    """
    global _provider
    if _provider is not None:
        return _provider

    settings = get_settings()
    if not settings.telemetry_enabled:
        return None

    from app.services.observability.span_exporter import PostgresSpanExporter

    # [Sampling] Always record in-process: unsampled spans never reach the Postgres exporter,
    # which would leave holes in the in-app trace view. Sample downstream in the collector.
    provider = TracerProvider(
        resource=Resource.create({"service.name": settings.otel_service_name}),
        sampler=ALWAYS_ON,
    )
    provider.add_span_processor(BatchSpanProcessor(PostgresSpanExporter()))

    if settings.otel_exporter_otlp_endpoint:
        headers = (
            settings.otel_exporter_otlp_headers.get_secret_value()
            if settings.otel_exporter_otlp_headers
            else None
        )
        provider.add_span_processor(
            _build_otlp_processor(settings.otel_exporter_otlp_endpoint, headers)
        )
        logger.info("[Telemetry] OTLP export enabled to %s", settings.otel_exporter_otlp_endpoint)

    _provider = provider
    return provider


def configure_tracer_provider(provider: TracerProvider | None) -> None:
    """Replaces the platform tracer provider, primarily for tests.

    Args:
        provider (TracerProvider | None): Provider to use, or None to disable tracing.
    """
    global _provider
    _provider = provider


def get_tracer() -> trace.Tracer:
    """Returns the platform tracer, or a no-op tracer when telemetry is disabled.

    Returns:
        trace.Tracer: Tracer used to create platform business spans.
    """
    if _provider is None:
        return trace.NoOpTracer()
    return _provider.get_tracer(TRACER_NAME)


def shutdown_telemetry() -> None:
    """Flushes pending spans and shuts the tracer provider down on application exit."""
    global _provider
    if _provider is not None:
        _provider.shutdown()
        _provider = None
