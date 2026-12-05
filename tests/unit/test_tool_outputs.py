"""Critical tests for context management: offloaded outputs, tool memory, steering, caching."""

import asyncio
import re
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool

from app.engine import langchain_tools
from app.engine.langchain_tools import run_agent_tool_loop
from app.engine.tool_outputs import (
    build_read_tool_output_tool,
    offload_tool_output,
    recent_tool_results_block,
)
from app.services.observability import TelemetryContext, set_telemetry_context


def _in_context(workspace_id: str, user_id: str, coro: Any) -> Any:
    """Runs a coroutine under a telemetry context, in its own task."""

    async def runner() -> Any:
        set_telemetry_context(TelemetryContext(workspace_id=workspace_id, user_id=user_id))
        return await coro()

    return asyncio.create_task(runner())


@pytest.mark.asyncio
async def test_large_output_is_offloaded_and_readable_by_its_owner_only() -> None:
    """A large output becomes a preview with a handle; only the same user reads it back."""
    big = "\n".join(f"line {i}: value {i * 7}" for i in range(4000)) + "\nNEEDLE found here"
    read_tool = build_read_tool_output_tool()

    async def offload() -> str:
        return offload_tool_output("crawler", big)

    message = await _in_context("ws-1", "user-1", offload)
    assert message.startswith("[Large output:") and len(message) < 5000
    handle = re.search(r"`(out_[0-9a-f]+)`", message)
    assert handle is not None

    async def read_range() -> str:
        return str(
            await read_tool.ainvoke({"handle": handle.group(1), "offset": 100, "limit": 200})
        )

    async def search() -> str:
        return str(await read_tool.ainvoke({"handle": handle.group(1), "query": "needle"}))

    chunk = await _in_context("ws-1", "user-1", read_range)
    assert chunk.startswith(f"[Characters 100-300 of {len(big)}.") and big[100:300] in chunk
    assert "NEEDLE found here" in await _in_context("ws-1", "user-1", search)
    # [Isolation] Same handle, other user or workspace: nothing
    assert "No stored output" in await _in_context("ws-1", "user-2", read_range)
    assert "No stored output" in await _in_context("ws-2", "user-1", read_range)
    assert offload_tool_output("calc", "42") == "42"


def test_recent_tool_results_block_summarizes_latest_turns() -> None:
    """Only the latest turns with tools are kept, one compact line per tool call."""
    turn = [
        {
            "type": "tool",
            "name": "search",
            "arguments": {"q": "x"},
            "status": "done",
            "output": "result " * 200,
        }
    ]
    block = recent_tool_results_block([[], turn, [], turn, turn, turn])
    assert block is not None
    assert block.count("- search(") == 3 and "Previous turn:" in block
    assert "3 turns ago:" in block and len(block) < 3200
    assert recent_tool_results_block([[], [{"type": "think", "name": "Reasoning"}]]) is None


@pytest.mark.asyncio
async def test_steering_notes_never_pose_as_the_user() -> None:
    """Failure feedback goes into the tool result and the system prompt, not a user message."""

    async def broken() -> str:
        raise RuntimeError("backend down")

    tool = StructuredTool.from_function(coroutine=broken, name="lookup", description="Look up")
    calls = [
        AIMessage(
            content="",
            tool_calls=[{"name": "lookup", "args": {}, "id": f"c{i}", "type": "tool_call"}],
        )
        for i in range(2)
    ]
    bound = MagicMock()
    bound.ainvoke = AsyncMock(side_effect=[*calls, AIMessage(content="Sorry")])
    model = MagicMock()
    model.bind_tools = MagicMock(return_value=bound)

    _ = [
        e
        async for e in run_agent_tool_loop(
            model, [SystemMessage(content="sys"), HumanMessage(content="go")], [tool]
        )
    ]

    last_turn = bound.ainvoke.call_args_list[-1].args[0]
    assert [m for m in last_turn if isinstance(m, HumanMessage)] == [HumanMessage(content="go")]
    tool_results = [m for m in last_turn if isinstance(m, ToolMessage)]
    assert "[Harness note]" in str(tool_results[-1].content)


@pytest.mark.asyncio
async def test_anthropic_models_get_prompt_caching() -> None:
    """Anthropic models are bound with cache_control; other providers are left as is."""
    anthropic = MagicMock()
    anthropic._llm_type = "anthropic-chat"
    openai = MagicMock()
    openai._llm_type = "openai-chat"

    langchain_tools._bind_tools(anthropic, [])
    langchain_tools._bind_tools(openai, [])

    anthropic.bind_tools.return_value.bind.assert_called_once_with(
        cache_control={"type": "ephemeral"}
    )
    openai.bind_tools.return_value.bind.assert_not_called()
