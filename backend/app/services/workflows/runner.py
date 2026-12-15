"""Executes workflow runs in the background, independent steps in parallel.

A run is created queued by the API with its frozen steps and their links; this module starts
each step once the steps it depends on have answered, saves every result as soon as it is
known (the editor polls the run to show progress), and stops at the first failed step or when
a cancel is requested.
"""

import asyncio
import logging
from typing import Any

from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal
from app.models.entities import current_utc_time
from app.models.workflows import Workflow, WorkflowRun
from app.services.observability import (
    end_span,
    mark_span_failed,
    set_span_io,
    start_root_span,
)
from app.services.workflows.graph import combine, render_prompt
from app.services.workflows.step import run_agent_step

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("queued", "running")

# [Lifetime] The loop keeps only weak references to tasks: hold them until they finish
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
    task = asyncio.get_running_loop().create_task(execute_run(run_id))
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
            raise RuntimeError("The workflow runner has no event loop.") from None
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
            db.query(WorkflowRun)
            .filter(WorkflowRun.status.in_(ACTIVE_STATUSES))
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


def _save_step(run_id: str, index: int, changes: dict[str, Any]) -> bool:
    """Updates one step of a run and tells whether the run should go on.

    Args:
        run_id (str): Run UUID.
        index (int): Step position.
        changes (dict[str, Any]): Fields to set on the step.

    Returns:
        bool: False when the run is gone or a cancel was requested.
    """
    with SessionLocal() as db:
        run = db.query(WorkflowRun).filter(WorkflowRun.id == run_id).first()
        if run is None:
            return False
        steps = [dict(step) for step in run.steps]
        steps[index].update(changes)
        run.steps = steps
        # [JSON] Reassigning is not always seen as a change of a JSON column
        flag_modified(run, "steps")
        db.commit()
        return not run.cancel_requested


def _finish(run_id: str, status: str, output: str | None, error: str | None) -> None:
    """Stores the end state of a run; steps never reached are marked skipped.

    Args:
        run_id (str): Run UUID.
        status (str): Final status.
        output (str | None): Answer of the last step.
        error (str | None): Why the run failed.
    """
    with SessionLocal() as db:
        run = db.query(WorkflowRun).filter(WorkflowRun.id == run_id).first()
        if run is None:
            return
        run.steps = [
            {**step, "status": "skipped"} if step.get("status") in ("pending", "running") else step
            for step in run.steps
        ]
        flag_modified(run, "steps")
        run.status = status
        run.output = output
        run.error = error
        run.finished_at = current_utc_time()
        db.commit()


def _step_message(step: dict[str, Any], run_input: str, steps: list[dict[str, Any]]) -> str:
    """Builds the message of a step from the answers of the steps linked into it.

    Args:
        step (dict[str, Any]): Step about to run.
        run_input (str): Text the run started from.
        steps (list[dict[str, Any]]): Every step of the run, with the outputs known so far.

    Returns:
        str: The rendered step prompt.
    """
    by_node = {other["node_id"]: other for other in steps}
    answers: list[tuple[str, str]] = []
    for source in step.get("after") or ["input"]:
        if source == "input":
            answers.append(("Input", run_input))
        elif source in by_node:
            other = by_node[source]
            answers.append(
                (f"Step {other['number']}: {other['agent_name']}", other.get("output") or "")
            )
    outputs = [
        other.get("output") if other.get("status") == "completed" else None for other in steps
    ]
    return render_prompt(str(step.get("prompt") or ""), run_input, combine(answers), outputs)


def _result(steps: list[dict[str, Any]]) -> str | None:
    """Merges the answers of the steps linked into Result.

    Args:
        steps (list[dict[str, Any]]): Completed steps of the run.

    Returns:
        str | None: The workflow result.
    """
    finals = [step for step in steps if step.get("feeds_result")] or steps[-1:]
    if not finals:
        return None
    return combine(
        [(f"Step {s['number']}: {s['agent_name']}", s.get("output") or "") for s in finals]
    )


async def execute_run(run_id: str) -> None:
    """Runs every step as soon as all the steps it depends on have answered.

    Steps that do not depend on each other run at the same time. The first failed step stops
    the launch of new steps; the ones already running finish, the rest are skipped.

    Args:
        run_id (str): Run UUID.
    """
    with SessionLocal() as db:
        run = db.query(WorkflowRun).filter(WorkflowRun.id == run_id).first()
        if run is None or run.status != "queued":
            return
        run.status = "running"
        db.commit()
        workspace_id, user_id = run.workspace_id, run.created_by
        run_input, steps = run.input, [dict(step) for step in run.steps]
        workflow_id = run.workflow_id
        name = db.query(Workflow.name).filter(Workflow.id == workflow_id).scalar()
    # [Trace Tree] One trace per run: every step's agent span nests under it
    root, parent = start_root_span(
        f"Workflow {name or 'run'}",
        workspace_id,
        "workflow",
        "CHAIN",
        {
            "platform.user_id": user_id,
            "user.id": user_id,
            "platform.workflow_id": workflow_id,
            "platform.workflow_run_id": run_id,
            "langfuse.trace.tags": ["workflow", name or "workflow"],
        },
    )
    set_span_io(root, input_text=run_input)

    def finish(status: str, output: str | None, error: str | None) -> None:
        """Saves the end of the run and closes its trace.

        Args:
            status (str): Final status.
            output (str | None): Final answer.
            error (str | None): Failure message.
        """
        _finish(run_id, status, output, error)
        root.set_attribute("platform.status", status)
        set_span_io(root, output_text=output)
        if status == "failed":
            mark_span_failed(root, error or "failed")
        end_span(root)

    index_of = {step["node_id"]: index for index, step in enumerate(steps)}
    pending = set(index_of)
    running: dict[asyncio.Task[Any], int] = {}
    failure: str | None = None
    cancelled = False

    def can_start(node_id: str) -> bool:
        """Tells whether every step a step waits for has answered.

        Args:
            node_id (str): Step node id.

        Returns:
            bool: True when the step can run now.
        """
        sources = [s for s in steps[index_of[node_id]].get("after") or [] if s != "input"]
        return all(
            steps[index_of[s]].get("status") == "completed" for s in sources if s in index_of
        )

    try:
        while True:
            if failure is None and not cancelled:
                for node_id in sorted(
                    (n for n in pending if can_start(n)), key=index_of.__getitem__
                ):
                    index = index_of[node_id]
                    message = _step_message(steps[index], run_input, steps)
                    steps[index].update({"status": "running", "input": message})
                    if not _save_step(run_id, index, {"status": "running", "input": message}):
                        cancelled = True
                        break
                    pending.discard(node_id)
                    # [Telemetry] Each step sets its own telemetry context, so it runs in its own task
                    task = asyncio.create_task(
                        run_agent_step(
                            workspace_id,
                            user_id,
                            str(steps[index]["agent_id"]),
                            message,
                            parent=parent,
                        )
                    )
                    running[task] = index
            if not running:
                break
            done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                index = running.pop(task)
                outcome = task.result()
                failed = outcome.error is not None
                changes = {
                    "status": "failed" if failed else "completed",
                    "output": outcome.output,
                    "error": outcome.error,
                    "latency_ms": outcome.latency_ms,
                    "limit_reached": outcome.limit_reached,
                }
                steps[index].update(changes)
                if not _save_step(run_id, index, changes):
                    cancelled = True
                if failed and failure is None:
                    failure = f"Step {steps[index]['number']} failed: {outcome.error}"
        if failure is not None:
            finish("failed", None, failure)
        elif cancelled or pending:
            finish("cancelled", None, None)
        else:
            finish("completed", _result(steps), None)
    except Exception as exc:
        logger.exception("[Workflows] Run %s crashed", run_id)
        for task in running:
            task.cancel()
        finish("failed", None, f"The run failed: {exc}")
