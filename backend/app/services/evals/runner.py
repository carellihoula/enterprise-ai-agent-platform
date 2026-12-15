"""Background execution of evaluation runs.

A run sends every case (times the repetitions) to the agent, a few at a time, scores each
answer and stores it as soon as it is done, so progress is visible while the run goes on. A
stop request is a flag in the database, read between attempts; a cost cap stops the run once
reached. Runs belong to the backend process: a restart marks unfinished runs as failed.
"""

import asyncio
import logging
import uuid
from decimal import Decimal
from typing import Any

from opentelemetry.context import Context
from opentelemetry.trace import Span

from app.core.database import SessionLocal
from app.models.entities import Agent, current_utc_time
from app.models.eval_schemas import EvalCaseChecks, EvalCriterion, EvalJudgeConfig
from app.models.evals import EvalDataset, EvalResult, EvalRun
from app.services.evals.attempt import (
    JUDGE_KIND,
    AttemptTarget,
    attempt_usage,
    run_agent_on_case,
)
from app.services.evals.judge import ask_judge, build_judge, judge_questions
from app.services.evals.scoring import (
    Attempt,
    Score,
    case_check_scores,
    criterion_scores,
    overall,
)
from app.services.evals.summary import run_summary
from app.services.evals.trajectory import trajectory_metrics
from app.services.observability import (
    TelemetryContext,
    end_span,
    get_telemetry_context,
    group_span,
    mark_span_failed,
    provider_display_name,
    set_span_io,
    set_telemetry_context,
    start_root_span,
)

logger = logging.getLogger(__name__)

# [Provider Quotas] A rate-limited attempt waits and runs again instead of failing the case
_RATE_LIMIT_MARKERS = ("429", "Too Many Requests", "RESOURCE_EXHAUSTED", "rate limit")
_RATE_LIMIT_WAITS_SECONDS = (20, 45)
# [Fair Share] Across all runs of this process, so one big run cannot starve chat traffic
_PROCESS_SLOTS = asyncio.Semaphore(6)
_TASKS: set[asyncio.Task[None]] = set()
_LOOP: asyncio.AbstractEventLoop | None = None


def bind_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Records the server event loop that background runs execute on.

    Args:
        loop (asyncio.AbstractEventLoop): The application's running loop.
    """
    global _LOOP
    _LOOP = loop


def _spawn(run_id: str) -> None:
    """Creates the run task on the current loop and keeps a reference to it.

    Args:
        run_id (str): Run UUID.
    """
    task = asyncio.get_running_loop().create_task(_execute(run_id))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


def start_run(run_id: str) -> None:
    """Starts a queued run in the background, from the event loop or from a worker thread.

    Args:
        run_id (str): Run UUID.

    Raises:
        RuntimeError: When called outside the loop before ``bind_event_loop``.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        # [Threads] Sync endpoints run in a worker thread with no loop: hand over to the server's
        if _LOOP is None:
            raise RuntimeError("The evaluation runner has no event loop.") from None
        _LOOP.call_soon_threadsafe(_spawn, run_id)
        return
    _spawn(run_id)


def fail_interrupted_runs() -> int:
    """Marks runs left unfinished by a previous process as failed.

    Returns:
        int: Number of runs marked.
    """
    with SessionLocal() as db:
        count = (
            db.query(EvalRun)
            .filter(EvalRun.status.in_(("queued", "running")))
            .update(
                {
                    "status": "failed",
                    "error": "Interrupted by a server restart.",
                    "finished_at": current_utc_time(),
                },
                synchronize_session=False,
            )
        )
        db.commit()
        return int(count)


def _load_attempts(run: EvalRun) -> list[tuple[dict[str, Any], int]]:
    """Lists the attempts of a run: every case once per repetition.

    Args:
        run (EvalRun): Run.

    Returns:
        list[tuple[dict[str, Any], int]]: ``(case, attempt number)`` pairs, cases first.
    """
    cases = run.snapshot.get("cases", [])
    return [(case, attempt) for attempt in range(1, run.repetitions + 1) for case in cases]


def _stop_reason(run_id: str, spent: float, limit: Decimal | None) -> str | None:
    """Tells whether a run must stop before its next attempt.

    Args:
        run_id (str): Run UUID.
        spent (float): Cost so far.
        limit (Decimal | None): Cost cap.

    Returns:
        str | None: Why it stops, or None to go on.
    """
    if limit is not None and spent >= float(limit):
        return f"Stopped at the cost limit of ${float(limit):.2f}."
    with SessionLocal() as db:
        flag = db.query(EvalRun.cancel_requested).filter(EvalRun.id == run_id).scalar()
    return "Stopped by the user." if flag else None


async def _score(
    run: EvalRun,
    case: dict[str, Any],
    attempt: Attempt,
    judge_config: EvalJudgeConfig | None,
    result_id: str,
    parent: Context | None = None,
) -> list[dict[str, Any]]:
    """Scores one answer on the dataset criteria and the case expectations.

    Args:
        run (EvalRun): Run.
        case (dict[str, Any]): Frozen case.
        attempt (Attempt): What the agent produced.
        judge_config (EvalJudgeConfig | None): Judge model.
        result_id (str): Attempt id, stored on the judge's calls.
        parent (Context | None, optional): Trace context of the attempt. Defaults to None.

    Returns:
        list[dict[str, Any]]: Score entries.
    """
    criteria = [EvalCriterion.model_validate(item) for item in run.snapshot.get("criteria", [])]
    scores = criterion_scores(criteria, attempt)
    scores += case_check_scores(EvalCaseChecks.model_validate(case.get("checks") or {}), attempt)
    questions = judge_questions(
        criteria, case["input"], attempt.output, case.get("expected_output"), attempt.retrieved
    )
    if questions and judge_config is not None:
        with SessionLocal() as db:
            judge = build_judge(db, run.workspace_id, judge_config)
        config = judge.provider_config
        previous = get_telemetry_context()
        # [Judge Usage] The agent's context is gone by now; open one so judge calls are
        # recorded, priced and tied to the attempt
        set_telemetry_context(
            TelemetryContext(
                workspace_id=run.workspace_id,
                user_id=run.created_by,
                agent_id=run.agent_id,
                eval_result_id=result_id,
                kind=JUDGE_KIND,
                otel_parent=parent,
                provider_config_id=config.id if config else None,
                provider_name=(
                    provider_display_name(config) if config else judge_config.provider_id
                ),
            )
        )
        try:
            with group_span(
                "judge", "judge", "EVALUATOR", {"platform.judge.questions": len(questions)}
            ):
                verdicts = await asyncio.gather(*(ask_judge(judge, item) for item in questions))
        finally:
            set_telemetry_context(previous)
        scores += list(verdicts)
    return [score.as_dict() for score in scores]


def _is_rate_limited(error: str | None) -> bool:
    """Tells whether an attempt failed because the provider refused too many requests.

    Args:
        error (str | None): Attempt error.

    Returns:
        bool: True for a quota or rate-limit refusal.
    """
    if not error:
        return False
    return any(marker in error for marker in _RATE_LIMIT_MARKERS)


async def _run_attempt(
    run: EvalRun, target: AttemptTarget, case: dict[str, Any], number: int, dataset_name: str
) -> float:
    """Runs, scores and stores one attempt.

    Args:
        run (EvalRun): Run.
        target (AttemptTarget): What to run.
        case (dict[str, Any]): Frozen case.
        number (int): Attempt number.
        dataset_name (str): Name of the dataset, for the trace name.

    Returns:
        float: Cost of the attempt (agent and judge), 0 when unpriced.
    """
    result_id = str(uuid.uuid4())
    # [Trace Tree] One trace per attempt: the agent, then the judge, then the scores
    root, parent = start_root_span(
        f"Evaluation {dataset_name}",
        run.workspace_id,
        "evaluation",
        "CHAIN",
        {
            "platform.user_id": run.created_by,
            "user.id": run.created_by,
            "platform.agent_id": run.agent_id,
            "gen_ai.agent.id": run.agent_id,
            "gen_ai.agent.version": run.agent_version_id,
            "langfuse.version": run.agent_version_id,
            "platform.eval_run_id": run.id,
            "platform.eval_result_id": result_id,
            "platform.eval_case_id": case["id"],
            "platform.eval_attempt": number,
            # [Grouping] All attempts of one run share a session in Langfuse and Phoenix
            "session.id": run.id,
            "langfuse.trace.tags": ["evaluation", dataset_name],
        },
    )
    try:
        return await _attempt_in_trace(run, target, case, number, result_id, root, parent)
    except BaseException as exc:
        end_span(root, exc)
        raise


async def _attempt_in_trace(
    run: EvalRun,
    target: AttemptTarget,
    case: dict[str, Any],
    number: int,
    result_id: str,
    root: Span,
    parent: Context,
) -> float:
    """Runs, scores and stores one attempt inside its trace, then closes the trace.

    Args:
        run (EvalRun): Run.
        target (AttemptTarget): What to run.
        case (dict[str, Any]): Frozen case.
        number (int): Attempt number.
        result_id (str): Attempt id.
        root (Span): Root span of the attempt.
        parent (Context): Context holding the root span.

    Returns:
        float: Cost of the attempt (agent and judge), 0 when unpriced.
    """
    set_span_io(root, input_text=case["input"])
    outcome = await run_agent_on_case(target, result_id, case["input"], parent)
    for wait in _RATE_LIMIT_WAITS_SECONDS:
        if not _is_rate_limited(outcome.error):
            break
        await asyncio.sleep(wait)
        # [Honest Cost] Same attempt id: the calls of the rejected try stay in its cost
        outcome = await run_agent_on_case(target, result_id, case["input"], parent)
    metrics = trajectory_metrics(outcome.steps, outcome.limit_reached)
    judge_config = EvalJudgeConfig.model_validate(run.judge) if run.judge else None
    scores: list[dict[str, Any]] = []
    if outcome.error is None:
        with SessionLocal() as db:
            agent_cost = attempt_usage(db, result_id).agent_cost_usd
        attempt = Attempt(
            output=outcome.output,
            metrics=metrics,
            cost_usd=agent_cost,
            latency_ms=outcome.latency_ms,
            retrieved=outcome.retrieved,
        )
        scores = await _score(run, case, attempt, judge_config, result_id, parent)
    with SessionLocal() as db:
        usage = attempt_usage(db, result_id)
        all_passed, share = overall([Score(**entry) for entry in scores])
        status = "error" if outcome.error else ("passed" if all_passed else "failed")
        db.add(
            EvalResult(
                id=result_id,
                run_id=run.id,
                case_id=case["id"],
                attempt=number,
                status=status,
                output=outcome.output,
                trajectory=outcome.steps,
                metrics={
                    **metrics.as_dict(),
                    "latency_ms": outcome.latency_ms,
                    "llm_calls": usage.llm_calls,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "agent_cost_usd": usage.agent_cost_usd,
                    "judge_cost_usd": usage.judge_cost_usd,
                },
                scores=scores,
                score=0.0 if outcome.error else share,
                first_try=(
                    status == "passed" and metrics.failed_tools == 0 and not metrics.limit_reached
                ),
                error=outcome.error,
            )
        )
        db.query(EvalRun).filter(EvalRun.id == run.id).update({"done": EvalRun.done + 1})
        db.commit()
    _close_attempt_trace(root, outcome.output, status, share, scores, outcome.error)
    return (usage.agent_cost_usd or 0.0) + (usage.judge_cost_usd or 0.0)


def _close_attempt_trace(
    root: Span,
    output: str,
    status: str,
    share: float,
    scores: list[dict[str, Any]],
    error: str | None,
) -> None:
    """Puts the verdict of an attempt on its trace and closes it.

    Args:
        root (Span): Root span of the attempt.
        output (str): Agent answer.
        status (str): ``passed``, ``failed`` or ``error``.
        share (float): Share of criteria met, 0 to 1.
        scores (list[dict[str, Any]]): Score entries.
        error (str | None): Why the agent could not answer.
    """
    set_span_io(root, output_text=output)
    root.set_attributes(
        {
            "platform.eval.status": status,
            "platform.eval.score": 0.0 if error else share,
            # [Readable Verdicts] One attribute per criterion, e.g. ``Cites a source: passed``
            "platform.eval.criteria": [
                f"{entry.get('name')}: {'passed' if entry.get('passed') else 'failed'}"
                for entry in scores
            ],
        }
    )
    if error:
        mark_span_failed(root, error)
    end_span(root)


async def _execute(run_id: str) -> None:
    """Executes a run to the end, then stores its summary.

    Args:
        run_id (str): Run UUID.
    """
    with SessionLocal() as db:
        run = db.query(EvalRun).filter(EvalRun.id == run_id).first()
        if run is None:
            return
        agent_exists = db.query(Agent.id).filter(Agent.id == run.agent_id).scalar() is not None
        run.status = "running"
        db.commit()
        db.refresh(run)
        dataset_name = (
            db.query(EvalDataset.name).filter(EvalDataset.id == run.dataset_id).scalar()
            or "dataset"
        )
        db.expunge(run)
    target = AttemptTarget(
        workspace_id=run.workspace_id,
        user_id=run.created_by,
        agent_id=run.agent_id,
        version_id=run.agent_version_id,
        block_side_effects=not run.allow_side_effect_tools,
    )
    stop: str | None = None if agent_exists else "The agent no longer exists."
    error: str | None = None
    spent = 0.0
    try:
        queue = _load_attempts(run)
        local = asyncio.Semaphore(max(1, run.concurrency))

        async def worker(case: dict[str, Any], number: int) -> None:
            nonlocal spent, stop
            async with local, _PROCESS_SLOTS:
                if stop is None:
                    stop = _stop_reason(run_id, spent, run.cost_limit_usd)
                if stop is not None:
                    return
                spent += await _run_attempt(run, target, case, number, dataset_name)

        await asyncio.gather(*(worker(case, number) for case, number in queue))
    except Exception as exc:
        logger.exception("[Evals] Run %s crashed", run_id)
        error = f"The run failed: {exc}"
    with SessionLocal() as db:
        results = db.query(EvalResult).filter(EvalResult.run_id == run_id).all()
        status = "failed" if error else ("cancelled" if stop else "completed")
        db.query(EvalRun).filter(EvalRun.id == run_id).update(
            {
                "status": status,
                "error": error or stop,
                "summary": run_summary(results),
                "finished_at": current_utc_time(),
            }
        )
        db.commit()
