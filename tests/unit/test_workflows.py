"""Critical tests of workflows: graph reading, parallel steps, and agent access at run time."""

import asyncio
import uuid
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_auth_context
from app.core.database import SessionLocal
from app.core.permissions import resolve_role_permissions
from app.main import app
from app.models.entities import Agent
from app.services.evals.attempt import AgentOutcome
from app.services.workflows import runner
from app.services.workflows.graph import combine, read_chain, render_prompt
from tests.conftest import ensure_test_tenant_in_db

MODEL = {"provider_id": "openai", "model_name": "gpt-4o-mini"}


def _graph(*steps: tuple[str, str | None, str]) -> dict[str, Any]:
    """Builds a Start -> steps -> End graph.

    Args:
        *steps (tuple[str, str | None, str]): Node id, agent id and prompt of each step.

    Returns:
        dict[str, Any]: Graph payload.
    """
    ids = ["start", *(step[0] for step in steps), "end"]
    nodes: list[dict[str, Any]] = [{"id": "start", "type": "start", "position": {"x": 0, "y": 0}}]
    for index, (node_id, agent_id, prompt) in enumerate(steps, start=1):
        nodes.append(
            {
                "id": node_id,
                "type": "agent",
                "position": {"x": 0, "y": index * 150},
                "data": {"agent_id": agent_id, "prompt": prompt},
            }
        )
    nodes.append({"id": "end", "type": "end", "position": {"x": 0, "y": 900}})
    edges = [
        {"id": f"{a}-{b}", "source": a, "target": b} for a, b in zip(ids, ids[1:], strict=False)
    ]
    return {"nodes": nodes, "edges": edges}


def _agent(client: TestClient, publish: bool = True) -> dict[str, Any]:
    """Creates an agent, published by default.

    Args:
        client (TestClient): Authenticated client.
        publish (bool, optional): Whether to publish a first version. Defaults to True.

    Returns:
        dict[str, Any]: Created agent.
    """
    agent = client.post(
        "/api/v1/agents",
        json={"model": MODEL, "name": f"wf-{uuid.uuid4().hex[:8]}", "instructions": "x"},
    ).json()
    if publish:
        published = client.post(f"/api/v1/agents/{agent['id']}/versions", json={"note": "v1"})
        assert published.status_code == 201, published.text
    return dict(agent)


def _diamond(agent_ids: list[str]) -> dict[str, Any]:
    """Builds Start -> a -> (b, c) -> d -> Result, where b and c run in parallel.

    Args:
        agent_ids (list[str]): Agents of a, b, c and d.

    Returns:
        dict[str, Any]: Graph payload.
    """
    spots = {"a": (0, 150), "b": (-200, 300), "c": (200, 300), "d": (0, 450)}
    prompts = {
        "a": "Summarize: {{input}}",
        "b": "Pros of {{previous}}",
        "c": "Cons of {{previous}}",
        "d": "",
    }
    nodes: list[dict[str, Any]] = [
        {"id": "start", "type": "start", "position": {"x": 0, "y": 0}},
        {"id": "end", "type": "end", "position": {"x": 0, "y": 600}},
    ]
    for (node_id, (x, y)), agent_id in zip(spots.items(), agent_ids, strict=True):
        nodes.append(
            {
                "id": node_id,
                "type": "agent",
                "position": {"x": x, "y": y},
                "data": {"agent_id": agent_id, "prompt": prompts[node_id]},
            }
        )
    links = [("start", "a"), ("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"), ("d", "end")]
    return {
        "nodes": nodes,
        "edges": [{"id": f"{s}-{t}", "source": s, "target": t} for s, t in links],
    }


def test_graph_reading_and_prompt_variables() -> None:
    """Steps are ordered after their dependencies, in waves; broken graphs explain why."""
    chain = read_chain(_diamond(["a1", "a2", "a3", "a4"]))
    assert chain.issues == []
    assert [(step.node_id, step.wave) for step in chain.steps] == [
        ("a", 1),
        ("b", 2),
        ("c", 2),
        ("d", 3),
    ]
    assert chain.steps[3].after == ["b", "c"] and chain.result_from == ["d"]

    looped = _diamond(["a1", "a2", "a3", "a4"])
    looped["edges"].append({"id": "d-a", "source": "d", "target": "a"})
    assert read_chain(looped).issues == [
        "Some links loop back to an earlier step. Remove the loop."
    ]

    broken = _graph(("a", None, ""))
    broken["edges"] = broken["edges"][:1]
    assert read_chain(broken).issues == [
        "Link the steps from Start to Result.",
        "1 step(s) are not on a path from Start to Result.",
    ]
    assert read_chain(_graph()).issues == ["Add at least one agent step."]

    assert render_prompt("", "ticket", "summary", []) == "summary"
    assert (
        render_prompt(
            "Reply to {{previous}} about {{input}}; {{step_1}} {{step_2}} {{step_9}}",
            "t",
            "s2",
            ["s1", None],
        )
        == "Reply to s2 about t; s1 {{step_2}} {{step_9}}"
    )
    assert combine([("A", "x"), ("B", "y")]) == "### A\n\nx\n\n### B\n\ny"


def test_parallel_branches_run_together_and_merge(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two branches run at the same time, and the step they join receives both answers."""
    started: list[str] = []
    monkeypatch.setattr("app.api.v1.workflows.start_run", started.append)
    agents = [_agent(api_client) for _ in range(4)]
    workflow = api_client.post(
        "/api/v1/workflows", json={"name": "Diamond", "graph": _diamond([a["id"] for a in agents])}
    ).json()
    in_flight, peak = 0, 0

    async def fake_step(
        workspace_id: str, user_id: Any, agent_id: str, message: str, parent: Any = None
    ) -> AgentOutcome:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.05)
        in_flight -= 1
        return AgentOutcome(output=f"<{message}>", latency_ms=50)

    monkeypatch.setattr(runner, "run_agent_step", fake_step)
    try:
        launched = api_client.post(
            f"/api/v1/workflows/{workflow['id']}/runs", json={"input": "plan"}
        )
        assert launched.status_code == 202, launched.text
        asyncio.run(runner.execute_run(started[-1]))
        run = api_client.get(f"/api/v1/workflows/{workflow['id']}/runs/{started[-1]}").json()
        assert run["status"] == "completed" and peak == 2
        merged = run["steps"][3]["input"]
        assert (
            f"### Step 2: {agents[1]['name']}" in merged and "<Pros of <Summarize: plan>>" in merged
        )
        assert (
            f"### Step 3: {agents[2]['name']}" in merged and "<Cons of <Summarize: plan>>" in merged
        )
        assert run["output"] == f"<{merged}>"
    finally:
        api_client.delete(f"/api/v1/workflows/{workflow['id']}")
        for agent in agents:
            api_client.delete(f"/api/v1/agents/{agent['id']}")


def test_run_chains_answers_and_stops_at_a_failed_step(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each step gets the previous answer; a failed step ends the run and skips the rest."""
    started: list[str] = []
    monkeypatch.setattr("app.api.v1.workflows.start_run", started.append)
    first, second, draft_only = _agent(api_client), _agent(api_client), _agent(api_client, False)
    workflow = api_client.post("/api/v1/workflows", json={"name": "Ticket"}).json()
    assert workflow["issues"] == ["Add at least one agent step."]
    try:
        graph = _graph(("s1", first["id"], "Summarize: {{input}}"), ("s2", draft_only["id"], ""))
        api_client.put(f"/api/v1/workflows/{workflow['id']}", json={"graph": graph})
        unpublished = api_client.post(
            f"/api/v1/workflows/{workflow['id']}/runs", json={"input": "t"}
        )
        assert unpublished.status_code == 422 and "Step 2: publish" in unpublished.text

        graph = _graph(
            ("s1", first["id"], "Summarize: {{input}}"),
            ("s2", second["id"], "Reply to {{previous}}"),
        )
        saved = api_client.put(f"/api/v1/workflows/{workflow['id']}", json={"graph": graph}).json()
        assert saved["runnable"] is True and saved["step_count"] == 2

        async def fake_step(
            workspace_id: str, user_id: Any, agent_id: str, message: str, parent: Any = None
        ) -> AgentOutcome:
            return AgentOutcome(output=f"<{message}>", latency_ms=5)

        monkeypatch.setattr(runner, "run_agent_step", fake_step)
        launched = api_client.post(
            f"/api/v1/workflows/{workflow['id']}/runs", json={"input": "printer broken"}
        )
        assert launched.status_code == 202, launched.text
        busy = api_client.post(f"/api/v1/workflows/{workflow['id']}/runs", json={"input": "again"})
        assert busy.status_code == 409
        asyncio.run(runner.execute_run(started[-1]))
        run = api_client.get(f"/api/v1/workflows/{workflow['id']}/runs/{started[-1]}").json()
        assert run["status"] == "completed"
        assert [step["input"] for step in run["steps"]] == [
            "Summarize: printer broken",
            "Reply to <Summarize: printer broken>",
        ]
        assert run["output"] == "<Reply to <Summarize: printer broken>>"

        async def failing_step(
            workspace_id: str, user_id: Any, agent_id: str, message: str, parent: Any = None
        ) -> AgentOutcome:
            return AgentOutcome(error="The model is unreachable.")

        monkeypatch.setattr(runner, "run_agent_step", failing_step)
        api_client.post(f"/api/v1/workflows/{workflow['id']}/runs", json={"input": "t"})
        asyncio.run(runner.execute_run(started[-1]))
        failed = api_client.get(f"/api/v1/workflows/{workflow['id']}/runs/{started[-1]}").json()
        assert failed["status"] == "failed" and failed["error"].startswith("Step 1 failed")
        assert [step["status"] for step in failed["steps"]] == ["failed", "skipped"]
    finally:
        api_client.delete(f"/api/v1/workflows/{workflow['id']}")
        for agent in (first, second, draft_only):
            api_client.delete(f"/api/v1/agents/{agent['id']}")


def test_member_cannot_use_or_run_a_private_agent(api_client: TestClient) -> None:
    """A workflow never lets someone reach an agent that is not shared with them."""
    owner = ensure_test_tenant_in_db(SessionLocal)
    with SessionLocal() as db:
        private = Agent(
            workspace_id=owner.workspace_id,
            created_by=owner.user_id,
            name=f"Private {uuid.uuid4().hex[:8]}",
            instructions="x",
            provider_id="openai",
            model_name="gpt-test",
            visibility="private",
        )
        db.add(private)
        db.commit()
        private_id = private.id
    workflow = api_client.post(
        "/api/v1/workflows", json={"name": "Private chain", "graph": _graph(("s1", private_id, ""))}
    ).json()
    member = replace(
        owner,
        user_id=str(uuid.uuid4()),
        role="builder",
        permissions=resolve_role_permissions("builder"),
    )
    app.dependency_overrides[get_auth_context] = lambda: member
    try:
        client = TestClient(app)
        edit = client.put(
            f"/api/v1/workflows/{workflow['id']}", json={"graph": _graph(("s1", private_id, "x"))}
        )
        assert edit.status_code == 422
        run = client.post(f"/api/v1/workflows/{workflow['id']}/runs", json={"input": "t"})
        assert run.status_code == 422 and "not shared with you" in run.text
    finally:
        app.dependency_overrides[get_auth_context] = lambda: owner
        api_client.delete(f"/api/v1/workflows/{workflow['id']}")
        app.dependency_overrides.pop(get_auth_context, None)
        with SessionLocal() as db:
            db.query(Agent).filter(Agent.id == private_id).delete()
            db.commit()
