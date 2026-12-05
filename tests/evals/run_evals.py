"""Runs the harness evaluation scenarios against a real model and reports the results.

Usage (from the repository root)::

    PYTHONPATH=backend EVAL_PROVIDER=openai EVAL_MODEL=gpt-4o-mini EVAL_API_KEY=... \\
        uv run python -m tests.evals.run_evals

Environment:
    EVAL_PROVIDER: Provider adapter id (openai, anthropic, google, groq, mistral, ...).
    EVAL_MODEL: Model name; without it (or without a key) the run is skipped.
    EVAL_API_KEY: Provider API key.
    EVAL_BASE_URL: Optional custom endpoint.
    EVAL_JUDGE: "1" to also score answers with an LLM judge (same model).
    EVAL_MIN_PASS_RATE: Pass rate below which the command fails (default 0.8).
    EVAL_SCENARIOS: Optional comma-separated scenario ids to run.
    EVAL_REPORT_DIR: Where reports are written (default tests/evals/reports).

The tool loop, policies and tools behave exactly as in production; only the tools are fakes
with known answers, so a failure points at the agent or the harness.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from app.engine.langchain_tools import run_agent_tool_loop
from app.engine.policies import parse_agent_policies
from app.engine.task_list import build_task_list_tool
from app.providers.llm.base import ChatMessage, MessageRole, ModelConfig
from app.providers.llm.langchain_provider import LangChainModelProvider, ProviderAdapterRegistry
from tests.evals.datasets.harness_scenarios import SCENARIOS, Scenario
from tests.evals.judges.checks import EvalRun, judge_answer

_SYSTEM_PROMPT = "You are a helpful assistant. Use your tools when they help; never invent data."
_SCENARIO_TIMEOUT_SECONDS = 180


def _build_model() -> LangChainModelProvider | None:
    """Builds the evaluated model from the environment.

    Returns:
        LangChainModelProvider | None: The model, or None when no model or key is configured.
    """
    model_name = os.environ.get("EVAL_MODEL", "").strip()
    api_key = os.environ.get("EVAL_API_KEY", "").strip()
    if not model_name or not api_key:
        return None
    provider = ProviderAdapterRegistry.get_provider(
        ModelConfig(
            provider_id=os.environ.get("EVAL_PROVIDER", "openai").strip(),
            model_name=model_name,
            temperature=0.0,
            api_key=api_key,
            base_url=os.environ.get("EVAL_BASE_URL") or None,
            system_prompt=_SYSTEM_PROMPT,
        )
    )
    if not isinstance(provider, LangChainModelProvider):
        raise SystemExit("The evaluated provider must support tool calling.")
    return provider


async def _run_scenario(provider: LangChainModelProvider, scenario: Scenario) -> EvalRun:
    """Runs one scenario through the production tool loop.

    Args:
        provider (LangChainModelProvider): Evaluated model.
        scenario (Scenario): Scenario to run.

    Returns:
        EvalRun: Answer, events and side effects of the run.
    """
    state: dict[str, Any] = {}
    # [Production Parity] Agents with tools get the task list, as in the chat endpoint
    tools = [*scenario.build_tools(state), build_task_list_tool()]
    messages = provider._format_messages(
        [ChatMessage(role=MessageRole.USER, content=scenario.prompt)], _SYSTEM_PROMPT
    )
    events: list[dict[str, Any]] = []
    started = time.perf_counter()
    error: str | None = None
    try:
        async with asyncio.timeout(_SCENARIO_TIMEOUT_SECONDS):
            async for evt in run_agent_tool_loop(
                provider.chat_model,
                messages,
                tools,
                max_iterations=scenario.max_steps,
                policy=parse_agent_policies({}),
                allow_hitl=False,
            ):
                events.append(evt)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    answer = "".join(str(e.get("delta_content", "")) for e in events if e.get("type") == "token")
    return EvalRun(
        answer=answer,
        events=events,
        state=state,
        seconds=time.perf_counter() - started,
        error=error,
    )


def _markdown(results: list[dict[str, Any]], pass_rate: float, model: str) -> str:
    """Formats the results as a Markdown report.

    Args:
        results (list[dict[str, Any]]): Per-scenario results.
        pass_rate (float): Share of passed scenarios.
        model (str): Evaluated model.

    Returns:
        str: Markdown report.
    """
    lines = [
        f"## Harness evals: {pass_rate:.0%} passed ({model})",
        "",
        "| Scenario | Result | Tool calls | Seconds | Judge | Failed checks |",
        "|---|---|---|---|---|---|",
    ]
    for item in results:
        judge = f"{item['judge_score']}/5" if item.get("judge_score") else "-"
        failed = "; ".join(item["failed_checks"]) or (item["error"] or "")
        lines.append(
            f"| {item['id']} | {'pass' if item['passed'] else 'FAIL'} | {item['tool_calls']} | "
            f"{item['seconds']:.1f} | {judge} | {failed} |"
        )
    return "\n".join(lines) + "\n"


async def main() -> int:
    """Runs the selected scenarios and writes the reports.

    Returns:
        int: Process exit code (1 when the pass rate is below the minimum).
    """
    provider = _build_model()
    if provider is None:
        print("Harness evals skipped: set EVAL_MODEL and EVAL_API_KEY to run them.")
        return 0
    selected = {s.strip() for s in os.environ.get("EVAL_SCENARIOS", "").split(",") if s.strip()}
    scenarios = [s for s in SCENARIOS if not selected or s.id in selected]
    use_judge = os.environ.get("EVAL_JUDGE") == "1"

    results: list[dict[str, Any]] = []
    for scenario in scenarios:
        run = await _run_scenario(provider, scenario)
        outcomes = [check(run) for check in scenario.checks]
        failed = [label for ok, label in outcomes if not ok]
        passed = run.error is None and not failed
        item: dict[str, Any] = {
            "id": scenario.id,
            "passed": passed,
            "failed_checks": failed,
            "error": run.error,
            "tool_calls": len(run.started()),
            "seconds": round(run.seconds, 2),
            "answer": run.answer[:2000],
        }
        if use_judge and scenario.rubric:
            score, reason = await judge_answer(
                provider.chat_model, scenario.prompt, scenario.rubric, run.answer
            )
            item.update(judge_score=score, judge_reason=reason)
        results.append(item)
        print(f"{'PASS' if passed else 'FAIL'} {scenario.id} ({run.seconds:.1f}s) {failed or ''}")

    pass_rate = sum(1 for r in results if r["passed"]) / max(len(results), 1)
    model = os.environ.get("EVAL_MODEL", "")
    report_dir = Path(os.environ.get("EVAL_REPORT_DIR", "tests/evals/reports"))
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "harness_evals.json").write_text(
        json.dumps({"model": model, "pass_rate": pass_rate, "results": results}, indent=2)
    )
    markdown = _markdown(results, pass_rate, model)
    (report_dir / "harness_evals.md").write_text(markdown)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(markdown)
    print(markdown)
    minimum = float(os.environ.get("EVAL_MIN_PASS_RATE", "0.8"))
    return 0 if pass_rate >= minimum else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
