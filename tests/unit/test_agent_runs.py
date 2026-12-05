"""Critical tests for durable runs, run budgets and multi-instance approvals."""

import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool

from app.core.database import SessionLocal
from app.engine.langchain_tools import run_agent_tool_loop
from app.engine.policies import ApprovalManager
from app.models.runs import AgentRun
from app.services import agent_runs
from app.services.agent_runs import TurnState, request_cancel, start_run, stream_run
from tests.conftest import TEST_USER_ID, TEST_WORKSPACE_ID, ensure_test_tenant_in_db


def _parse(frames: list[str]) -> list[dict[str, Any]]:
    """Decodes SSE frames into payloads."""
    return [json.loads(frame[6:]) for frame in frames if frame.startswith("data: {")]


async def _start(produce: Any, finish: Any, timeout: float = 30.0) -> str:
    """Starts a run in the test workspace."""
    ensure_test_tenant_in_db()
    return start_run(
        workspace_id=TEST_WORKSPACE_ID,
        user_id=TEST_USER_ID,
        session_id=None,
        agent_id=None,
        produce=produce,
        finish=finish,
        timeout_seconds=timeout,
    )


@pytest.mark.asyncio
async def test_run_survives_disconnect_and_replays_from_any_point() -> None:
    """A run finishes without listeners; a late client replays exactly what it missed."""
    finished: list[tuple[str, str]] = []

    async def produce(state: TurnState) -> AsyncGenerator[dict[str, Any], None]:
        for word in ("one ", "two ", "three"):
            state.content += word
            yield {"delta_content": word, "finish_reason": "stop"}
            await asyncio.sleep(0.2)
        yield {"tool_event": {"type": "tool_end", "tool_name": "t", "ok": True}}

    async def finish(state: TurnState, status: str) -> None:
        finished.append((state.content, status))

    run_id = await _start(produce, finish)
    # [Disconnect] Nobody listens while it runs
    while not finished:
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.1)

    events = _parse([frame async for frame in stream_run(run_id)])
    text = "".join(e.get("delta_content", "") for e in events)
    seqs = [e["seq"] for e in events if "seq" in e]
    assert finished == [("one two three", "completed")]
    assert text == "one two three" and seqs == list(range(1, len(seqs) + 1))
    later = _parse([frame async for frame in stream_run(run_id, after=seqs[-2])])
    assert [e["seq"] for e in later if "seq" in e] == [seqs[-1]]
    agent_runs._CHANNELS.pop(run_id, None)
    remote = _parse([frame async for frame in stream_run(run_id)])
    assert [e["seq"] for e in remote if "seq" in e] == seqs


@pytest.mark.asyncio
async def test_stop_and_time_limit_keep_partial_results() -> None:
    """A stopped or timed-out run ends with its status and still saves what it produced."""
    results: dict[str, tuple[str, str]] = {}

    def endless(label: str) -> Any:
        async def produce(state: TurnState) -> AsyncGenerator[dict[str, Any], None]:
            state.content = f"partial {label}"
            yield {"delta_content": state.content, "finish_reason": "stop"}
            await asyncio.sleep(30)
            yield {"delta_content": "never", "finish_reason": "stop"}

        return produce

    def finish_for(label: str) -> Any:
        async def finish(state: TurnState, status: str) -> None:
            results[label] = (state.content, status)

        return finish

    stopped = await _start(endless("stop"), finish_for("stop"))
    timed = await _start(endless("time"), finish_for("time"), timeout=0.5)
    await asyncio.sleep(0.3)
    request_cancel(stopped)
    while len(results) < 2:
        await asyncio.sleep(0.05)

    assert results == {"stop": ("partial stop", "cancelled"), "time": ("partial time", "timed_out")}
    with SessionLocal() as db:
        statuses = dict(
            db.query(AgentRun.id, AgentRun.status).filter(AgentRun.id.in_([stopped, timed])).all()
        )
    assert statuses == {stopped: "cancelled", timed: "timed_out"}


def test_runs_are_private_to_their_user(api_client: TestClient) -> None:
    """Another user's run cannot be followed or stopped, even in the same workspace."""
    ensure_test_tenant_in_db()
    with SessionLocal() as db:
        run = AgentRun(workspace_id=TEST_WORKSPACE_ID, user_id=str(uuid.uuid4()), status="running")
        db.add(run)
        db.commit()
        run_id = run.id
    try:
        assert api_client.get(f"/api/v1/chat/runs/{run_id}/stream").status_code == 404
        assert api_client.post(f"/api/v1/chat/runs/{run_id}/cancel").status_code == 404
    finally:
        with SessionLocal() as db:
            db.query(AgentRun).filter(AgentRun.id == run_id).delete()
            db.commit()


@pytest.mark.asyncio
async def test_token_budget_stops_tool_calls() -> None:
    """Once the run used its token budget, the agent answers instead of calling tools."""
    calls: list[str] = []

    async def search() -> str:
        calls.append("search")
        return "result"

    tool = StructuredTool.from_function(coroutine=search, name="search", description="Search")
    heavy = AIMessage(
        content="",
        tool_calls=[{"name": "search", "args": {}, "id": "c1", "type": "tool_call"}],
        usage_metadata={"input_tokens": 1500, "output_tokens": 600, "total_tokens": 2100},
    )
    bound = MagicMock()
    bound.ainvoke = AsyncMock(side_effect=[heavy, AIMessage(content="Answer from what I have")])
    model = MagicMock()
    model.bind_tools = MagicMock(return_value=bound)

    events = [
        e
        async for e in run_agent_tool_loop(
            model, [HumanMessage(content="go")], [tool], token_budget=2000
        )
    ]

    assert calls == ["search"]
    assert bound.ainvoke.await_count == 2
    final_prompt = bound.ainvoke.call_args_list[-1].args[0]
    assert "Token budget reached" in str(final_prompt[0].content)
    assert events[-1] == {"type": "token", "delta_content": "Answer from what I have"}


@pytest.mark.asyncio
async def test_approval_decided_on_another_instance_unblocks_the_run() -> None:
    """A decision stored by any backend instance releases the waiting run."""
    running_instance, other_instance = ApprovalManager(), ApprovalManager()
    request = running_instance.create_request(
        "write_file", {"path": "x"}, "High impact", workspace_id="ws-a", user_id="user-a"
    )
    waiter = asyncio.create_task(running_instance.wait_for_decision(request.approval_id, 5.0))
    await asyncio.sleep(0.1)

    assert other_instance.resolve(request.approval_id, "approve", "ws-a", "user-a") is True
    assert await asyncio.wait_for(waiter, timeout=3) == "approve"
