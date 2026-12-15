"""Critical tests for agent evaluations: scoring, the tool sandbox, regressions and a full run."""

import asyncio
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.engine.eval_sandbox import eval_sandbox
from app.engine.policies import evaluate_tool_call, parse_agent_policies
from app.engine.tool_metadata import READ_ONLY
from app.models.eval_schemas import EvalCaseChecks, EvalCriterion
from app.models.evals import EvalResult
from app.services.evals import runner
from app.services.evals.attempt import AgentOutcome
from app.services.evals.judge import parse_verdict
from app.services.evals.scoring import (
    Attempt,
    Score,
    case_check_scores,
    criterion_scores,
    overall,
)
from app.services.evals.summary import compare_runs
from app.services.evals.trajectory import trajectory_metrics

MODEL = {"provider_id": "openai", "model_name": "gpt-4o-mini"}

# [Fixture] A lead agent that searched the web, had a write refused, delegated once (the
# sub-agent's own tool failed) and kept a task list
STEPS: list[dict[str, Any]] = [
    {"type": "think", "name": "Reasoning", "status": "done", "text": "Plan"},
    {"type": "tool", "name": "update_task_list", "status": "done"},
    {"type": "tool", "name": "web_search", "status": "done", "output": "https://a.example"},
    {
        "type": "tool",
        "name": "crm__update_record",
        "status": "error",
        "output": '{"error": "Blocked by governance policy: Blocked during evaluation"}',
    },
    {
        "type": "tool",
        "name": "delegate_task",
        "status": "done",
        "arguments": {"subagent": "Researcher", "task": "Find figures"},
        "children": [{"type": "tool", "name": "fetch_webpage", "status": "error", "output": "404"}],
    },
]


def _criterion(type_: str, value: Any = None, name: str | None = None) -> EvalCriterion:
    """Builds a dataset criterion.

    Args:
        type_ (str): Criterion type.
        value (Any): Its value.
        name (str | None): Label; the type when omitted.

    Returns:
        EvalCriterion: Criterion.
    """
    return EvalCriterion(type=type_, name=name or type_, value=value)  # type: ignore[arg-type]


def test_scoring_reads_the_answer_and_the_trajectory() -> None:
    """Steps count the agent's own actions, refusals are not failures, nested calls are
    tracked, and every rule gives a readable reason."""
    metrics = trajectory_metrics(STEPS, limit_reached=False)
    assert metrics.steps == 3  # [Bookkeeping] The task list is not a step
    assert metrics.nested_steps == 1
    assert metrics.blocked_tools == 1
    assert metrics.failed_tools == 1  # [Nested] The sub-agent's failed fetch
    assert metrics.delegations == ["Researcher"]

    attempt = Attempt(
        output="EV sales rose 20% (https://a.example, https://b.example).",
        metrics=metrics,
        cost_usd=0.002,
        latency_ms=4200,
    )
    rule_scores = criterion_scores(
        [
            _criterion("min_urls", 2),
            _criterion("max_steps", 2),
            _criterion("no_failed_tools"),
            _criterion("judge_rubric", "Is it sourced?"),
        ],
        attempt,
    )
    assert [(s.name, s.passed) for s in rule_scores] == [
        ("min_urls", True),
        ("max_steps", False),
        ("no_failed_tools", False),
    ]  # [Judge] Rubrics are left to the judge

    checks = EvalCaseChecks(
        must_contain=["20%"],
        expected_tools=["update_record", "sql_query"],
        forbidden_tools=["web_search"],
        expected_subagents=["researcher"],
    )
    by_id = {s.criterion_id: s for s in case_check_scores(checks, attempt)}
    assert by_id["case:must_contain"].passed
    # [Short Names] crm__update_record matches "update_record"; sql_query was never called
    assert not by_id["case:expected_tools"].passed
    assert "sql_query" in by_id["case:expected_tools"].reason
    assert not by_id["case:forbidden_tools"].passed
    assert by_id["case:expected_subagents"].passed
    # [Bookkeeping] Not a step, but still a tool a case can expect
    planned = case_check_scores(EvalCaseChecks(expected_tools=["update_task_list"]), attempt)
    assert planned[0].passed

    assert overall([]) == (True, 1.0)
    assert overall([Score("a", "a", "output", True, ""), Score("b", "b", "output", False, "")]) == (
        False,
        0.5,
    )
    assert parse_verdict('```json\n{"passed": true, "reason": "Cites sources."}\n```') == (
        True,
        "Cites sources.",
    )
    assert parse_verdict("I think it is fine") is None


def test_sandbox_blocks_tools_that_change_data() -> None:
    """Inside an evaluation only read-only tools and delegation run, and approvals are
    refused instead of waiting for nobody; outside, the agent policy alone decides."""
    reader = SimpleNamespace(metadata=dict(READ_ONLY))
    writer = SimpleNamespace(metadata={})
    approval_policy = parse_agent_policies({"require_approval_tools": ["web_search"]})

    assert evaluate_tool_call("send_email", {}, None, tool=writer).decision == "allow"
    with eval_sandbox():
        assert evaluate_tool_call("send_email", {}, None, tool=writer).decision == "deny"
        assert evaluate_tool_call("web_search", {}, None, tool=reader).decision == "allow"
        assert evaluate_tool_call("delegate_task", {}, None, tool=writer).decision == "allow"
        approval = evaluate_tool_call("web_search", {}, approval_policy, tool=reader)
        assert approval.decision == "deny"
    with eval_sandbox(block_side_effects=False):
        assert evaluate_tool_call("send_email", {}, None, tool=writer).decision == "allow"
        assert evaluate_tool_call("web_search", {}, approval_policy, tool=reader).decision == "deny"


def _result(case_id: str, attempt: int, status: str) -> EvalResult:
    """Builds an unsaved attempt.

    Args:
        case_id (str): Case id.
        attempt (int): Attempt number.
        status (str): passed or failed.

    Returns:
        EvalResult: Attempt.
    """
    return EvalResult(
        case_id=case_id, attempt=attempt, status=status, output=status, metrics={"steps": 1}
    )


def test_regressions_need_most_attempts_to_fail() -> None:
    """One unlucky attempt out of three does not make a regression; a majority does."""
    cases = {"cases": [{"id": "a", "input": "A"}, {"id": "b", "input": "B"}]}
    base = SimpleNamespace(snapshot=cases)
    target = SimpleNamespace(snapshot=cases)
    base_results = [_result(c, n, "passed") for c in ("a", "b") for n in (1, 2, 3)]
    target_results = [
        _result("a", 1, "passed"),
        _result("a", 2, "failed"),
        _result("a", 3, "passed"),
        _result("b", 1, "failed"),
        _result("b", 2, "failed"),
        _result("b", 3, "passed"),
    ]
    changes = {
        entry["case_id"]: entry["change"]
        for entry in compare_runs(base, base_results, target, target_results)  # type: ignore[arg-type]
    }
    assert changes == {"a": "unchanged_pass", "b": "regression"}


def test_run_scores_every_case_and_compares_draft_with_live(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dataset runs on the live version and on the draft; the summary of the agent shows
    the draft regression the publish dialog warns about."""
    started: list[str] = []
    monkeypatch.setattr("app.services.evals.datasets.start_run", started.append)

    async def fake_agent(
        target: Any, result_id: str, question: str, parent: Any = None
    ) -> AgentOutcome:
        # [Fake Agent] The live version answers in French, the draft forgot to
        answer = "Bonjour" if target.version_id else "Hello"
        return AgentOutcome(output=f"{answer}: {question}", latency_ms=10)

    async def fake_judge(judge: Any, item: Any) -> Score:
        return Score(item.criterion.id, item.criterion.name, "judge", True, "Polite.")

    monkeypatch.setattr(runner, "run_agent_on_case", fake_agent)
    monkeypatch.setattr(runner, "ask_judge", fake_judge)
    monkeypatch.setattr(runner, "build_judge", lambda *args: SimpleNamespace(provider_config=None))

    suffix = uuid.uuid4().hex[:8]
    agent = api_client.post(
        "/api/v1/agents", json={"model": MODEL, "name": f"eval-{suffix}", "instructions": "v1"}
    ).json()
    assert (
        api_client.post(
            f"/api/v1/agents/{agent['id']}/versions", json={"note": "update"}
        ).status_code
        == 201
    )
    created = api_client.post(
        "/api/v1/evals/datasets",
        json={
            "agent_id": agent["id"],
            "name": "Greetings",
            "criteria": [
                {"type": "contains", "name": "Answers in French", "value": "bonjour"},
                {"type": "judge_rubric", "name": "Polite", "value": "Is the answer polite?"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    dataset = created.json()
    no_case = api_client.post(f"/api/v1/evals/datasets/{dataset['id']}/runs", json={})
    assert no_case.status_code == 409
    for question in ("Greet me", "Say hi"):
        case = api_client.post(
            f"/api/v1/evals/datasets/{dataset['id']}/cases", json={"input": question}
        )
        assert case.status_code == 201, case.text
    no_judge = api_client.post(f"/api/v1/evals/datasets/{dataset['id']}/runs", json={})
    assert no_judge.status_code == 409 and "judge" in no_judge.text

    settings = {**dataset, "judge": {"provider_id": "openai", "model_name": "gpt-4o-mini"}}
    assert (
        api_client.put(f"/api/v1/evals/datasets/{dataset['id']}", json=settings).status_code == 200
    )
    # [Draft Changes] The draft must differ from v1 so its runs are told apart
    api_client.put(f"/api/v1/agents/{agent['id']}", json={"model": MODEL, "instructions": "v2"})

    runs = {}
    for target in ("1", "draft"):
        launched = api_client.post(
            f"/api/v1/evals/datasets/{dataset['id']}/runs", json={"target": target}
        )
        assert launched.status_code == 201, launched.text
        asyncio.run(runner._execute(started[-1]))
        runs[target] = api_client.get(f"/api/v1/evals/runs/{started[-1]}").json()

    live, draft = runs["1"], runs["draft"]
    assert live["status"] == "completed" and live["target_label"] == "v1"
    assert live["summary"]["pass_rate"] == 1.0 and len(live["results"]) == 2
    assert draft["summary"]["pass_rate"] == 0.0
    failed = next(s for s in draft["results"][0]["scores"] if not s["passed"])
    assert failed["name"] == "Answers in French"
    assert draft["baseline_run_id"] == live["id"]

    comparison = api_client.get(
        "/api/v1/evals/compare", params={"base": live["id"], "target": draft["id"]}
    ).json()
    assert comparison["same_dataset"] is True and comparison["regressions"] == 2

    summary = api_client.get(f"/api/v1/evals/agents/{agent['id']}/summary").json()
    assert summary["draft"]["id"] == draft["id"]
    assert summary["live"]["id"] == live["id"]
    assert summary["regressions"] == 2

    # [Deletion] A finished run goes away with its attempts; the dataset keeps the others
    assert api_client.delete(f"/api/v1/evals/runs/{draft['id']}").status_code == 204
    assert api_client.get(f"/api/v1/evals/runs/{draft['id']}").status_code == 404
    remaining = api_client.get("/api/v1/evals/runs", params={"dataset_id": dataset["id"]}).json()
    assert [run["id"] for run in remaining] == [live["id"]]


def test_runs_start_from_the_worker_threads_of_sync_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sync endpoints run in threads without an event loop; the run still starts on the
    server loop instead of failing the request."""
    executed: list[str] = []

    async def fake_execute(run_id: str) -> None:
        executed.append(run_id)

    monkeypatch.setattr(runner, "_execute", fake_execute)

    async def scenario() -> None:
        runner.bind_event_loop(asyncio.get_running_loop())
        await asyncio.to_thread(runner.start_run, "run-1")
        for _ in range(20):
            if executed:
                break
            await asyncio.sleep(0.01)

    asyncio.run(scenario())
    assert executed == ["run-1"]
