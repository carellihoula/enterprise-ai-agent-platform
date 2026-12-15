"""OpenTelemetry tracer provider bootstrap for the platform.

OpenTelemetry is the tracing backbone: every chat turn, LLM call, and tool execution is a
span. Spans fan out in-process to:

* the ``PostgresSpanExporter`` (always on), which feeds the in-app trace view, and
* on self-hosted installs, an optional copy to the company's own tool (Langfuse, Phoenix,
  Jaeger, or any OTLP/HTTP receiver), see ``app.services.observability.export``.

Usage and cost accounting deliberately does not depend on this pipeline; see
``app.models.observability.LlmCall``.
"""

import logging

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TRACER_NAME = "enterprise_ai_agent_platform"

_provider: TracerProvider | None = None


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

    # [Self-Hosted Only] The copy to the company's own tool (Langfuse, Phoenix...) is set in
    # Settings > Instance and can change at runtime; the SaaS keeps traces in the platform
    if settings.deployment_mode == "self_hosted":
        from app.services.observability.export import export_processor

        provider.add_span_processor(export_processor)
        export_processor.start_polling()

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
