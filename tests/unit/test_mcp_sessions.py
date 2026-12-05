"""Critical tests for per-run MCP sessions and the tool schema cache."""

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from app.engine import mcp_sessions
from app.models.mcp import McpServerPayload

PAYLOAD = McpServerPayload(name="srv", type="http", url="https://mcp.example.com/mcp")


@pytest.mark.asyncio
async def test_run_reuses_one_connection_and_closes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """All calls of a run share one connection, which closes when the run ends."""
    opened: list[asyncio.Event] = []
    session = SimpleNamespace(
        call_tool=AsyncMock(return_value=SimpleNamespace(content=[SimpleNamespace(text="ok")]))
    )

    async def fake_hold(
        payload: McpServerPayload,
        on_ready: Callable[[Any], None],
        stop: asyncio.Event,
        workspace_id: str | None = None,
    ) -> None:
        opened.append(stop)
        on_ready(session)
        await stop.wait()

    monkeypatch.setattr(mcp_sessions, "hold_mcp_session", fake_hold)
    key = mcp_sessions.server_fingerprint("srv-1", PAYLOAD)

    async with mcp_sessions.mcp_run_sessions() as sessions:
        results = await asyncio.gather(
            *(
                mcp_sessions.call_tool_in_run(sessions, key, PAYLOAD, "t", {"i": i}, "ws")
                for i in range(3)
            )
        )
        assert results == ["ok", "ok", "ok"]
        assert len(opened) == 1 and not opened[0].is_set()

    assert opened[0].is_set()
    assert mcp_sessions.current_mcp_sessions() is None


@pytest.mark.asyncio
async def test_schema_cache_skips_rediscovery_and_tracks_config() -> None:
    """A server's tools are fetched once per configuration, then served from the cache."""
    mcp_sessions.clear_schema_cache()
    fetch = AsyncMock(return_value=[{"name": "a", "description": "", "inputSchema": {}}])
    key = mcp_sessions.server_fingerprint("srv-cache", PAYLOAD)

    first = await mcp_sessions.cached_tool_schemas(key, PAYLOAD, "ws", fetch)
    second = await mcp_sessions.cached_tool_schemas(key, PAYLOAD, "ws", fetch)

    assert first == second and fetch.await_count == 1
    changed = PAYLOAD.model_copy(update={"url": "https://mcp.example.com/v2"})
    assert mcp_sessions.server_fingerprint("srv-cache", changed) != key
