"""MCP connections kept open for one agent run, and a cache of server tool lists.

Without them, every tool call started a new connection (a new sandbox container for stdio
servers), so stateful servers lost their state between calls (a browser forgot its page) and
each call paid the start-up time; and every chat turn rediscovered every server's tools before
the first token.

- ``McpRunSessions`` opens each server lazily on first use and keeps it for the whole run;
  parallel calls share it. Each run, and each sub-agent run, has its own sessions.
- The schema cache keeps each server's tool list for a while, keyed by its configuration, so
  turns usually start without connecting to anything.
"""

import asyncio
import contextlib
import hashlib
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from mcp import ClientSession

from app.engine.mcp_client import (
    connect_timeout,
    discover_tool_schemas,
    format_tool_result,
    hold_mcp_session,
)
from app.models.mcp import McpServerPayload

logger = logging.getLogger(__name__)

SCHEMA_TTL_SECONDS = 600.0
_CLOSE_TIMEOUT_SECONDS = 10.0


@dataclass
class _HeldSession:
    """An open connection and the task holding it."""

    session: ClientSession
    task: asyncio.Task[None]
    stop: asyncio.Event


@dataclass
class _CachedSchemas:
    """A server's tool list and when it was fetched."""

    schemas: list[dict[str, Any]]
    fetched_at: float
    refreshing: bool = False


def server_fingerprint(server_id: str, payload: McpServerPayload) -> str:
    """Identifies a server configuration, so any change gets fresh connections and tools.

    Args:
        server_id (str): Server row UUID.
        payload (McpServerPayload): Effective configuration (catalog command applied).

    Returns:
        str: Stable hash; secrets only enter it hashed.
    """
    config = payload.model_dump(include={"type", "command", "args", "url", "env", "headers"})
    digest = hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()
    return f"{server_id}:{digest[:24]}"


class McpRunSessions:
    """Server connections shared by the tool calls of one agent run."""

    def __init__(self) -> None:
        """Starts with no open connection."""
        self._held: dict[str, _HeldSession] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._closed = False

    async def _open(
        self, key: str, payload: McpServerPayload, workspace_id: str | None
    ) -> ClientSession:
        """Opens a connection held by a background task.

        Args:
            key (str): Server fingerprint.
            payload (McpServerPayload): Server configuration.
            workspace_id (str | None): Owning workspace.

        Returns:
            ClientSession: Initialized session.

        Raises:
            TimeoutError: If the server does not start in time.
            Exception: The connection error raised by the transport.
        """
        ready: asyncio.Future[ClientSession] = asyncio.get_running_loop().create_future()
        stop = asyncio.Event()

        def on_ready(session: ClientSession) -> None:
            if not ready.done():
                ready.set_result(session)

        task = asyncio.create_task(hold_mcp_session(payload, on_ready, stop, workspace_id))
        waiters: set[asyncio.Future[Any]] = {ready, task}
        done, _ = await asyncio.wait(
            waiters, timeout=connect_timeout(payload), return_when=asyncio.FIRST_COMPLETED
        )
        if ready in done:
            self._held[key] = _HeldSession(session=ready.result(), task=task, stop=stop)
            return ready.result()
        stop.set()
        if task in done:
            raise task.exception() or RuntimeError("The MCP server closed during start-up.")
        task.cancel()
        raise TimeoutError("Timed out while starting the MCP server.")

    async def session(
        self, key: str, payload: McpServerPayload, workspace_id: str | None
    ) -> ClientSession:
        """Returns the open session of a server, opening it on first use.

        Args:
            key (str): Server fingerprint.
            payload (McpServerPayload): Server configuration.
            workspace_id (str | None): Owning workspace.

        Returns:
            ClientSession: Initialized session.

        Raises:
            RuntimeError: If the run is already over.
        """
        if self._closed:
            raise RuntimeError("The agent run is over.")
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            held = self._held.get(key)
            if held is not None and not held.task.done():
                return held.session
            self._held.pop(key, None)
            return await self._open(key, payload, workspace_id)

    async def run(
        self,
        key: str,
        payload: McpServerPayload,
        workspace_id: str | None,
        operation: Callable[[ClientSession], Awaitable[Any]],
        timeout_seconds: float,
    ) -> Any:
        """Runs an operation on a server's session, dropping the session if it breaks.

        Args:
            key (str): Server fingerprint.
            payload (McpServerPayload): Server configuration.
            workspace_id (str | None): Owning workspace.
            operation (Callable[[ClientSession], Awaitable[Any]]): Work to do on the session.
            timeout_seconds (float): Limit for the operation itself.

        Returns:
            Any: What the operation returns.
        """
        session = await self.session(key, payload, workspace_id)
        try:
            return await asyncio.wait_for(operation(session), timeout=timeout_seconds)
        except Exception:
            held = self._held.get(key)
            # [Recovery] A dead transport is dropped so the next call reconnects
            if held is not None and held.task.done():
                self._held.pop(key, None)
            raise

    async def aclose(self) -> None:
        """Closes every connection of the run (stops stdio sandbox containers)."""
        self._closed = True
        held = list(self._held.values())
        self._held.clear()
        for item in held:
            item.stop.set()
        tasks = [item.task for item in held]
        if not tasks:
            return
        _, pending = await asyncio.wait(tasks, timeout=_CLOSE_TIMEOUT_SECONDS)
        for task in pending:
            task.cancel()


_CURRENT: ContextVar[McpRunSessions | None] = ContextVar("mcp_run_sessions", default=None)


def current_mcp_sessions() -> McpRunSessions | None:
    """Returns the connections of the current agent run, if one is active.

    Returns:
        McpRunSessions | None: Run sessions, or None outside a run.
    """
    return _CURRENT.get()


@contextlib.contextmanager
def use_mcp_sessions(sessions: McpRunSessions) -> Iterator[McpRunSessions]:
    """Makes existing run sessions the active ones for the enclosed code, without closing them.

    Used when a run spans several tasks (a streaming response runs in its own task): the
    owner creates the sessions, each part of the run activates them, the owner closes them.

    Args:
        sessions (McpRunSessions): Sessions of the run.

    Yields:
        McpRunSessions: The same sessions.
    """
    token = _CURRENT.set(sessions)
    try:
        yield sessions
    finally:
        _CURRENT.reset(token)


@contextlib.asynccontextmanager
async def mcp_run_sessions() -> AsyncIterator[McpRunSessions]:
    """Gives the enclosed agent run its own MCP connections, closed when it ends.

    Yields:
        McpRunSessions: Connections of the run.
    """
    sessions = McpRunSessions()
    token = _CURRENT.set(sessions)
    try:
        yield sessions
    finally:
        _CURRENT.reset(token)
        await sessions.aclose()


async def call_tool_in_run(
    sessions: McpRunSessions,
    key: str,
    payload: McpServerPayload,
    tool_name: str,
    arguments: dict[str, Any],
    workspace_id: str | None,
    timeout_seconds: float = 30.0,
) -> str:
    """Calls a tool on the run's connection to a server.

    Args:
        sessions (McpRunSessions): Connections of the run.
        key (str): Server fingerprint.
        payload (McpServerPayload): Server configuration.
        tool_name (str): Tool exposed by the server.
        arguments (dict[str, Any]): Call arguments.
        workspace_id (str | None): Owning workspace.
        timeout_seconds (float): Limit for the call.

    Returns:
        str: Text result.
    """

    async def _call(session: ClientSession) -> str:
        return format_tool_result(
            await session.call_tool(tool_name, arguments=arguments), tool_name
        )

    return str(await sessions.run(key, payload, workspace_id, _call, timeout_seconds))


# [Process Cache] Tool lists by server fingerprint; each worker keeps its own copy
_SCHEMAS: dict[str, _CachedSchemas] = {}


def clear_schema_cache() -> None:
    """Forgets every cached tool list (used by tests and after server changes)."""
    _SCHEMAS.clear()


async def _fetch_schemas(
    key: str,
    payload: McpServerPayload,
    workspace_id: str | None,
    fetch_fallback: Callable[[], Awaitable[list[dict[str, Any]]]],
) -> list[dict[str, Any]]:
    """Fetches a server's tools, on the run's connection when a run is active.

    Args:
        key (str): Server fingerprint.
        payload (McpServerPayload): Server configuration.
        workspace_id (str | None): Owning workspace.
        fetch_fallback (Callable): One-off discovery used outside a run.

    Returns:
        list[dict[str, Any]]: Tool schemas.
    """
    sessions = current_mcp_sessions()
    if sessions is None:
        schemas = await fetch_fallback()
    else:
        # [Warm Start] The connection opened for discovery is then reused by the tool calls
        schemas = await sessions.run(
            key, payload, workspace_id, discover_tool_schemas, connect_timeout(payload)
        )
    _SCHEMAS[key] = _CachedSchemas(schemas=schemas, fetched_at=time.monotonic())
    return schemas


async def _refresh_in_background(
    key: str,
    payload: McpServerPayload,
    workspace_id: str | None,
    fetch_fallback: Callable[[], Awaitable[list[dict[str, Any]]]],
) -> None:
    """Refreshes a stale tool list without delaying the current turn.

    Args:
        key (str): Server fingerprint.
        payload (McpServerPayload): Server configuration.
        workspace_id (str | None): Owning workspace.
        fetch_fallback (Callable): One-off discovery.
    """
    try:
        schemas = await fetch_fallback()
        _SCHEMAS[key] = _CachedSchemas(schemas=schemas, fetched_at=time.monotonic())
    except Exception as exc:
        logger.warning(f"[MCP Tools] Background refresh failed for {key}: {exc}")
        cached = _SCHEMAS.get(key)
        if cached is not None:
            cached.refreshing = False


_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


async def cached_tool_schemas(
    key: str,
    payload: McpServerPayload,
    workspace_id: str | None,
    fetch_fallback: Callable[[], Awaitable[list[dict[str, Any]]]],
) -> list[dict[str, Any]]:
    """Returns a server's tool schemas, from the cache when possible.

    A fresh entry is used as is; a stale one is used while a background task refreshes it;
    without an entry the tools are fetched now.

    Args:
        key (str): Server fingerprint.
        payload (McpServerPayload): Server configuration.
        workspace_id (str | None): Owning workspace.
        fetch_fallback (Callable): One-off discovery used outside a run and for refreshes.

    Returns:
        list[dict[str, Any]]: Tool schemas.
    """
    cached = _SCHEMAS.get(key)
    if cached is None:
        return await _fetch_schemas(key, payload, workspace_id, fetch_fallback)
    if time.monotonic() - cached.fetched_at > SCHEMA_TTL_SECONDS and not cached.refreshing:
        cached.refreshing = True
        task = asyncio.create_task(
            _refresh_in_background(key, payload, workspace_id, fetch_fallback)
        )
        # [GC Safety] Keep a reference so the refresh task is not collected mid-flight
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_TASKS.discard)
    return cached.schemas
