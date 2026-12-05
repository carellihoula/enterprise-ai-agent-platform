"""Unit tests for LangChain tool adapters and the agent tool-calling loop."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.engine.langchain_tools import build_langchain_tools_for_agent, run_agent_tool_loop
from app.engine.tool_metadata import READ_ONLY
from app.models.entities import Agent, McpServer


def _make_memory_db() -> Session:
    """Creates an isolated in-memory SQLite session with all ORM tables initialized.

    Returns:
        Session: Active SQLAlchemy session for testing.
    """
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return session_local()


@pytest.mark.asyncio
async def test_build_langchain_tools_resolves_builtin_and_mcp() -> None:
    """Verifies builtin and enabled MCP tools on an Agent convert into StructuredTools."""
    db = _make_memory_db()
    try:
        mcp_row = McpServer(
            name="playwright",
            transport="stdio",
            command="playwright-mcp",
            args=[],
            env={},
            headers={},
            # [Catalog Policy] The SaaS platform only runs approved stdio servers from the catalog
            extra={"catalog_id": "playwright"},
        )
        agent = Agent(
            name="Research Agent",
            instructions="Use tools when needed.",
            provider_id="openai",
            model_name="gpt-4o-mini",
            tools=[
                {"type": "builtin", "name": "calculator"},
                {"type": "mcp", "name": "playwright"},
            ],
        )
        db.add(mcp_row)
        db.add(agent)
        db.commit()

        fake_mcp_schemas = [
            {
                "name": "browser_navigate",
                "description": "Navigate to a URL.",
                "inputSchema": {
                    "type": "object",
                    "required": ["url"],
                    "properties": {"url": {"type": "string", "description": "Target URL"}},
                },
            }
        ]
        with patch(
            "app.engine.langchain_tools.list_mcp_tool_schemas",
            new=AsyncMock(return_value=fake_mcp_schemas),
        ):
            tools = await build_langchain_tools_for_agent(agent, db)

        tool_names = {t.name for t in tools}
        assert tool_names == {"calculator", "playwright__browser_navigate"}
    finally:
        db.close()


@pytest.mark.asyncio
async def test_run_agent_tool_loop_executes_tool_calls_and_streams_final_answer() -> None:
    """Verifies run_agent_tool_loop runs a tool_call round and emits lifecycle + token events."""
    db = _make_memory_db()
    try:
        agent = Agent(
            name="Math Agent",
            instructions="Calculate accurately.",
            provider_id="openai",
            model_name="gpt-4o-mini",
            tools=[{"type": "builtin", "name": "calculator"}],
        )
        tools = await build_langchain_tools_for_agent(agent, db)

        first_ai = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "calculator",
                    "args": {"expression": "6 * 7"},
                    "id": "call_1",
                    "type": "tool_call",
                }
            ],
        )
        second_ai = AIMessage(content="The result is 42.")

        bound_model = MagicMock()
        bound_model.ainvoke = AsyncMock(side_effect=[first_ai, second_ai])

        chat_model = MagicMock()
        chat_model.bind_tools = MagicMock(return_value=bound_model)

        events: list[dict[str, Any]] = []
        async for evt in run_agent_tool_loop(
            chat_model, [HumanMessage(content="What is 6 * 7?")], tools
        ):
            events.append(evt)

        assert [e["type"] for e in events] == ["tool_start", "tool_end", "token"]
        assert events[0]["tool_name"] == "calculator"
        assert events[1]["ok"] is True
        assert events[2]["delta_content"] == "The result is 42."

        # Verify ToolMessage was appended before the second model call
        second_call_messages = bound_model.ainvoke.call_args_list[1].args[0]
        tool_msg_payload = json.loads(str(second_call_messages[-1].content))
        assert tool_msg_payload["ok"] is True
        assert tool_msg_payload["result"]["result"] == 42
    finally:
        db.close()


@pytest.mark.asyncio
async def test_duplicate_guard_allows_repeats_after_state_changes() -> None:
    """An identical call runs again once another tool ran in between, not right after itself."""
    runs: list[str] = []

    async def snapshot() -> str:
        runs.append("snapshot")
        return f"page {len(runs)}"

    async def click() -> str:
        runs.append("click")
        return "clicked"

    tools = [
        StructuredTool.from_function(coroutine=snapshot, name="snapshot", description="Read page"),
        StructuredTool.from_function(coroutine=click, name="click", description="Click"),
    ]

    def call(name: str, index: int) -> AIMessage:
        return AIMessage(
            content="",
            tool_calls=[{"name": name, "args": {}, "id": f"c{index}", "type": "tool_call"}],
        )

    bound = MagicMock()
    bound.ainvoke = AsyncMock(
        side_effect=[
            call("snapshot", 1),
            call("click", 2),
            call("snapshot", 3),
            call("snapshot", 4),
            AIMessage(content="Done"),
        ]
    )
    model = MagicMock()
    model.bind_tools = MagicMock(return_value=bound)

    events = [e async for e in run_agent_tool_loop(model, [HumanMessage(content="go")], tools)]

    assert runs == ["snapshot", "click", "snapshot"]
    skipped = [e for e in events if e["type"] == "tool_end" and e["ok"] is False]
    assert len(skipped) == 1 and "Duplicate call" in skipped[0]["output"]


@pytest.mark.asyncio
async def test_read_only_calls_of_a_round_run_in_parallel() -> None:
    """Read-only tools of one round run together; their results keep their own call ids."""
    started = {"a": asyncio.Event(), "b": asyncio.Event()}

    async def lookup(key: str) -> str:
        started[key].set()
        other = "b" if key == "a" else "a"
        # [Parallelism] Times out if the two lookups ran one after the other
        await asyncio.wait_for(started[other].wait(), timeout=2)
        return f"value {key}"

    tool = StructuredTool.from_function(
        coroutine=lookup, name="lookup", description="Look up", metadata=dict(READ_ONLY)
    )
    calls = [
        {"name": "lookup", "args": {"key": k}, "id": f"c-{k}", "type": "tool_call"}
        for k in ("a", "b")
    ]
    bound = MagicMock()
    bound.ainvoke = AsyncMock(
        side_effect=[AIMessage(content="", tool_calls=calls), AIMessage(content="Done")]
    )
    model = MagicMock()
    model.bind_tools = MagicMock(return_value=bound)

    events = [e async for e in run_agent_tool_loop(model, [HumanMessage(content="go")], [tool])]

    ends = {e["call_id"]: e for e in events if e["type"] == "tool_end"}
    assert ends["c-a"]["ok"] and ends["c-b"]["ok"]
    tool_messages = bound.ainvoke.call_args_list[1].args[0][-2:]
    assert {(m.tool_call_id, m.content) for m in tool_messages} == {
        ("c-a", "value a"),
        ("c-b", "value b"),
    }
