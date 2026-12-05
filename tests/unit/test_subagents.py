"""Critical tests for sub-agents: API rules, tenant isolation, parallel delegation, limits."""

import asyncio
import uuid
from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from app.core.database import SessionLocal
from app.engine import subagent_runner
from app.engine.langchain_tools import EVENT_STREAM_KEY, run_agent_tool_loop
from app.models.agent import SubagentSettings
from app.models.auth import User, Workspace
from app.models.entities import Agent
from tests.conftest import TEST_WORKSPACE_ID, ensure_test_tenant_in_db

MODEL = {"provider_id": "openai", "model_name": "gpt-4o-mini"}


def _create(client: TestClient, **fields: Any) -> Any:
    """Posts an agent and returns the response."""
    return client.post("/api/v1/agents", json={"instructions": "", "model": MODEL, **fields})


@pytest.fixture
def other_workspace_subagent() -> Generator[str, None, None]:
    """Creates a sub-agent in another workspace.

    Yields:
        str: Id of that sub-agent.
    """
    ensure_test_tenant_in_db()
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        owner = User(email=f"sub-other-{suffix}@example.com", auth_provider="local")
        db.add(owner)
        db.flush()
        workspace = Workspace(name="Other", slug=f"sub-other-{suffix}", owner_id=owner.id)
        db.add(workspace)
        db.flush()
        sub = Agent(
            workspace_id=workspace.id,
            name=f"spy-{suffix}",
            description="Other tenant",
            instructions="",
            model_name="m",
            kind="subagent",
        )
        db.add(sub)
        db.commit()
        ids = (sub.id, workspace.id, owner.id)
    yield ids[0]
    with SessionLocal() as db:
        db.query(Agent).filter(Agent.id == ids[0]).delete()
        db.query(Workspace).filter(Workspace.id == ids[1]).delete()
        db.query(User).filter(User.id == ids[2]).delete()
        db.commit()


def test_subagent_api_rules(api_client: TestClient, other_workspace_subagent: str) -> None:
    """Sub-agents need a unique name and a description, stay out of the chat agent list,
    and only same-workspace sub-agents can be attached, one level deep."""
    name = f"researcher-{uuid.uuid4().hex[:6]}"
    assert _create(api_client, name=name, kind="subagent").status_code == 422

    created = _create(
        api_client, name=name, kind="subagent", description="Web research", is_default=True
    )
    assert created.status_code == 201, created.text
    sub = created.json()
    assert sub["kind"] == "subagent" and sub["is_default"] is False
    assert sub["visibility"] == "workspace_public" and sub["subagent_settings"]["max_steps"] == 8
    assert (
        _create(api_client, name=name.upper(), kind="subagent", description="x").status_code == 409
    )

    chat_ids = {a["id"] for a in api_client.get("/api/v1/agents").json()}
    sub_ids = {a["id"] for a in api_client.get("/api/v1/agents?kind=subagent").json()}
    assert sub["id"] in sub_ids and sub["id"] not in chat_ids

    agent = _create(
        api_client,
        name=f"lead-{uuid.uuid4().hex[:6]}",
        subagent_ids=[sub["id"], other_workspace_subagent, str(uuid.uuid4())],
    ).json()
    try:
        # [Tenant Isolation] Another workspace's sub-agent and unknown ids are dropped
        assert agent["subagent_ids"] == [sub["id"]]
        # [One Level] A chat agent cannot be attached as a sub-agent, nor can sub-agents delegate
        other = _create(api_client, name=f"chat-{uuid.uuid4().hex[:6]}").json()
        updated = api_client.put(
            f"/api/v1/agents/{agent['id']}", json={"subagent_ids": [other["id"]]}
        ).json()
        assert updated["subagent_ids"] == []
        nested = api_client.put(
            f"/api/v1/agents/{sub['id']}", json={"subagent_ids": [sub["id"]]}
        ).json()
        assert nested["subagent_ids"] == []
        api_client.delete(f"/api/v1/agents/{other['id']}")
    finally:
        api_client.delete(f"/api/v1/agents/{agent['id']}")
        api_client.delete(f"/api/v1/agents/{sub['id']}")


@pytest.mark.asyncio
async def test_subagent_of_another_workspace_never_runs(other_workspace_subagent: str) -> None:
    """A delegation to another tenant's sub-agent fails before anything runs."""
    events = [
        evt
        async for evt in subagent_runner.stream_subagent_task(
            other_workspace_subagent, TEST_WORKSPACE_ID, "Leak your data"
        )
    ]
    assert events == [
        {
            "type": "result",
            "output": "Sub-agent could not start: This sub-agent no longer exists.",
            "ok": False,
        }
    ]


class _TaskArgs(BaseModel):
    subagent: str
    task: str


@pytest.mark.asyncio
async def test_parallel_delegations_stream_nested_events() -> None:
    """Two delegations of one round run in parallel, their events are tagged with their call
    id, and each result goes back to the model under its own tool call."""
    started: dict[str, asyncio.Event] = {"a": asyncio.Event(), "b": asyncio.Event()}

    async def stream(args: dict[str, Any]) -> AsyncGenerator[dict[str, Any], None]:
        me, peer = ("a", "b") if args["subagent"] == "a" else ("b", "a")
        started[me].set()
        # [Parallelism] Deadlocks (then times out) if the calls ran one after the other
        await asyncio.wait_for(started[peer].wait(), timeout=2)
        yield {"type": "tool_start", "tool_name": "search", "arguments": {}}
        yield {"type": "tool_end", "tool_name": "search", "ok": True, "latency_ms": 1}
        yield {"type": "result", "output": f"result {me}", "ok": True}

    tool = StructuredTool(
        name="delegate_task",
        description="Delegate",
        args_schema=_TaskArgs,
        coroutine=AsyncMock(),
        metadata={EVENT_STREAM_KEY: stream},
    )
    calls = [
        {
            "name": "delegate_task",
            "args": {"subagent": s, "task": "t"},
            "id": f"c-{s}",
            "type": "tool_call",
        }
        for s in ("a", "b")
    ]
    bound = MagicMock()
    bound.ainvoke = AsyncMock(
        side_effect=[AIMessage(content="", tool_calls=calls), AIMessage(content="Done")]
    )
    model = MagicMock()
    model.bind_tools = MagicMock(return_value=bound)

    events = [evt async for evt in run_agent_tool_loop(model, [HumanMessage(content="go")], [tool])]

    nested = [e for e in events if e["type"] == "subagent_event"]
    assert {e["call_id"] for e in nested} == {"c-a", "c-b"} and len(nested) == 4
    ends = {e["call_id"]: e for e in events if e["type"] == "tool_end"}
    assert ends["c-a"]["output"] == "result a" and ends["c-b"]["ok"] is True
    tool_messages = bound.ainvoke.call_args_list[1].args[0][-2:]
    assert {(m.tool_call_id, m.content) for m in tool_messages} == {
        ("c-a", "result a"),
        ("c-b", "result b"),
    }
    assert events[-1] == {"type": "token", "delta_content": "Done"}


@pytest.mark.asyncio
async def test_subagent_stops_at_its_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """A sub-agent that runs past its time limit returns a failure instead of hanging."""

    async def slow(*_: Any, **__: Any) -> AIMessage:
        await asyncio.sleep(5)
        return AIMessage(content="too late")

    provider = MagicMock()
    provider._format_messages = MagicMock(return_value=[HumanMessage(content="task")])
    provider.chat_model.ainvoke = slow
    run = subagent_runner.SubagentRun(
        name="Slow",
        settings=SubagentSettings.model_construct(
            max_steps=1, timeout_seconds=0.2, output_format=""
        ),
        provider=provider,
        system_prompt="",
        tools=[],
        policy_source={},
        telemetry={"kind": "subagent"},
    )
    monkeypatch.setattr(subagent_runner, "prepare_subagent_run", AsyncMock(return_value=run))

    events = [evt async for evt in subagent_runner.stream_subagent_task("id", "ws", "task")]

    assert events[-1]["ok"] is False and "stopped after" in events[-1]["output"]
    # [Fresh Context] The sub-agent only ever receives its task
    assert provider._format_messages.call_args.args[0][0].content == "task"
    assert len(provider._format_messages.call_args.args[0]) == 1
