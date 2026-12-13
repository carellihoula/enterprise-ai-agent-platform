"""Request-scoped telemetry context propagated through ``contextvars``.

The context carries tenant identifiers and the OpenTelemetry parent context of the
current chat turn. LLM callbacks, tool span helpers, and background tasks spawned with
``asyncio.create_task`` all inherit it implicitly, which avoids threading workspace,
agent, and session identifiers through every provider and engine signature.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

from opentelemetry.context import Context


@dataclass(frozen=True)
class TelemetryContext:
    """Immutable tenant and trace context for the current unit of work.

    Args:
        workspace_id (str): Owning Workspace UUID; required for any persisted record.
        user_id (str | None, optional): Triggering user UUID. Defaults to None.
        agent_id (str | None, optional): Executing agent UUID. Defaults to None.
        agent_version_id (str | None, optional): Published version of that agent; None for a
            draft. Defaults to None.
        session_id (str | None, optional): Conversation session UUID. Defaults to None.
        eval_result_id (str | None, optional): Evaluation attempt the calls belong to.
            Defaults to None.
        kind (str, optional): Purpose of the LLM calls made in this scope. Defaults to "chat".
        provider_config_id (str | None, optional): Workspace provider configuration used for
            the calls; the stable key for prices. Defaults to None (environment keys).
        provider_name (str | None, optional): Provider display name at call time (custom name
            for custom providers). Defaults to None, meaning the adapter identifier.
        otel_parent (Context | None, optional): OpenTelemetry context holding the turn
            root span, used as explicit parent for child spans. Defaults to None.
    """

    workspace_id: str
    user_id: str | None = None
    agent_id: str | None = None
    agent_version_id: str | None = None
    session_id: str | None = None
    eval_result_id: str | None = None
    kind: str = "chat"
    provider_config_id: str | None = None
    provider_name: str | None = None
    otel_parent: Context | None = None


_CURRENT: ContextVar[TelemetryContext | None] = ContextVar("telemetry_context", default=None)


def get_telemetry_context() -> TelemetryContext | None:
    """Returns the telemetry context active for the current task.

    Returns:
        TelemetryContext | None: Active context, or None outside instrumented scopes.
    """
    return _CURRENT.get()


def set_telemetry_context(ctx: TelemetryContext | None) -> None:
    """Sets the telemetry context for the remainder of the current task.

    Used inside streaming generators, where a ``with`` block cannot span the yields
    without risking context detach errors when the client disconnects.

    Args:
        ctx (TelemetryContext | None): Context to activate.
    """
    _CURRENT.set(ctx)


@contextmanager
def telemetry_scope(**overrides: Any) -> Iterator[TelemetryContext | None]:
    """Temporarily overrides fields of the active telemetry context.

    Args:
        **overrides (Any): ``TelemetryContext`` fields to replace (e.g. ``kind``).

    Yields:
        TelemetryContext | None: The overridden context, or None when no context is active.
    """
    current = _CURRENT.get()
    if current is None:
        yield None
        return
    token = _CURRENT.set(replace(current, **overrides))
    try:
        yield _CURRENT.get()
    finally:
        _CURRENT.reset(token)
