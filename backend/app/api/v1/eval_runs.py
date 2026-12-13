"""API endpoints for evaluation runs: launch, follow, stop, compare and summarize per agent."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.agents import can_modify_agent, can_view_agent
from app.api.v1.eval_common import load_agent, load_dataset, load_run, run_brief, user_names
from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.models.entities import Agent
from app.models.eval_schemas import (
    EvalAgentSummary,
    EvalCaseComparison,
    EvalComparisonResponse,
    EvalResultResponse,
    EvalRunBrief,
    EvalRunCreate,
    EvalRunDetail,
)
from app.models.evals import EvalDataset, EvalResult, EvalRun
from app.services.agent_versions import load_draft_config, stable_hash
from app.services.evals.datasets import launch_run
from app.services.evals.summary import compare_runs, find_baseline

router = APIRouter(prefix="/evals", tags=["Evaluations"])

ReadCtx = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))]
WriteCtx = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))]
Db = Annotated[Session, Depends(get_db)]


def _results(db: Session, run_id: str) -> list[EvalResult]:
    """Loads the attempts of a run in case order.

    Args:
        db (Session): Database session.
        run_id (str): Run UUID.

    Returns:
        list[EvalResult]: Attempts.
    """
    return (
        db.query(EvalResult)
        .filter(EvalResult.run_id == run_id)
        .order_by(EvalResult.created_at)
        .all()
    )


def _detail(db: Session, run: EvalRun, agent: Agent, ctx: AuthContext) -> EvalRunDetail:
    """Builds the full view of a run.

    Args:
        db (Session): Database session.
        run (EvalRun): Run.
        agent (Agent): Its agent.
        ctx (AuthContext): Caller context.

    Returns:
        EvalRunDetail: Full view.
    """
    dataset = db.query(EvalDataset).filter(EvalDataset.id == run.dataset_id).first()
    baseline = find_baseline(db, run, agent.active_version_id)
    brief = run_brief(run, user_names(db, [run.created_by]))
    return EvalRunDetail(
        **brief.model_dump(),
        dataset_name=dataset.name if dataset else "Deleted dataset",
        agent_name=agent.name,
        repetitions=run.repetitions,
        allow_side_effect_tools=run.allow_side_effect_tools,
        cost_limit_usd=float(run.cost_limit_usd) if run.cost_limit_usd is not None else None,
        concurrency=run.concurrency,
        judge=run.judge,
        error=run.error,
        cases=run.snapshot.get("cases", []),
        criteria=run.snapshot.get("criteria", []),
        results=[
            EvalResultResponse.model_validate(result, from_attributes=True)
            for result in _results(db, run.id)
        ],
        baseline_run_id=baseline.id if baseline else None,
        can_edit=can_modify_agent(agent, ctx),
    )


@router.post(
    "/datasets/{dataset_id}/runs", response_model=EvalRunBrief, status_code=status.HTTP_201_CREATED
)
def launch(dataset_id: str, payload: EvalRunCreate, ctx: WriteCtx, db: Db) -> EvalRunBrief:
    """Launches an evaluation of a dataset on the draft or a published version.

    Args:
        dataset_id (str): Dataset UUID.
        payload (EvalRunCreate): Target, repetitions and cost cap.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalRunBrief: The queued run.
    """
    dataset, agent = load_dataset(db, dataset_id, ctx, edit=True)
    run = launch_run(
        db,
        dataset,
        agent,
        payload.target,
        payload.repetitions,
        payload.cost_limit_usd,
        ctx.user_id,
        concurrency=payload.concurrency,
    )
    record_audit_event(
        db=db,
        action="eval.run.launch",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="eval_run",
        resource_id=run.id,
        metadata={"dataset_id": dataset.id, "agent_id": agent.id, "target": payload.target},
        commit=True,
    )
    return run_brief(run)


@router.get("/runs", response_model=list[EvalRunBrief], status_code=status.HTTP_200_OK)
def list_runs(
    ctx: ReadCtx,
    db: Db,
    dataset_id: Annotated[str | None, Query(max_length=36)] = None,
    agent_id: Annotated[str | None, Query(max_length=36)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[EvalRunBrief]:
    """Lists runs of the agents the caller can see, newest first.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        dataset_id (str | None, optional): Only runs of this dataset. Defaults to None.
        agent_id (str | None, optional): Only runs of this agent. Defaults to None.
        limit (int, optional): Maximum runs. Defaults to 50.

    Returns:
        list[EvalRunBrief]: Runs.
    """
    query = db.query(EvalRun).filter(EvalRun.workspace_id == ctx.workspace_id)
    if dataset_id:
        query = query.filter(EvalRun.dataset_id == dataset_id)
    if agent_id:
        query = query.filter(EvalRun.agent_id == agent_id)
    runs = query.order_by(EvalRun.created_at.desc()).limit(limit).all()
    agents = {
        a.id: a for a in db.query(Agent).filter(Agent.id.in_({r.agent_id for r in runs})).all()
    }
    visible = {aid for aid, a in agents.items() if can_view_agent(db, a, ctx)}
    runs = [r for r in runs if r.agent_id in visible]
    names = user_names(db, [r.created_by for r in runs])
    return [run_brief(r, names) for r in runs]


@router.get("/runs/{run_id}", response_model=EvalRunDetail, status_code=status.HTTP_200_OK)
def get_run(run_id: str, ctx: ReadCtx, db: Db) -> EvalRunDetail:
    """Returns a run with its frozen cases and every attempt.

    Args:
        run_id (str): Run UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalRunDetail: Run.
    """
    run, agent = load_run(db, run_id, ctx, edit=False)
    return _detail(db, run, agent, ctx)


@router.post("/runs/{run_id}/cancel", response_model=EvalRunBrief, status_code=status.HTTP_200_OK)
def cancel_run(run_id: str, ctx: WriteCtx, db: Db) -> EvalRunBrief:
    """Asks a run to stop; attempts in progress finish, no new one starts.

    Args:
        run_id (str): Run UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalRunBrief: The run.

    Raises:
        DomainError: 409 when the run already ended.
    """
    run, _agent = load_run(db, run_id, ctx, edit=True)
    if run.status not in ("queued", "running"):
        raise DomainError(
            message="This evaluation already ended.",
            error_code="EVAL_RUN_ENDED",
            status_code=status.HTTP_409_CONFLICT,
        )
    run.cancel_requested = True
    record_audit_event(
        db=db,
        action="eval.run.cancel",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="eval_run",
        resource_id=run.id,
        metadata={"dataset_id": run.dataset_id},
    )
    db.commit()
    db.refresh(run)
    return run_brief(run)


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(run_id: str, ctx: WriteCtx, db: Db) -> None:
    """Deletes a finished run with its attempts; the LLM calls stay in usage history.

    Args:
        run_id (str): Run UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Raises:
        DomainError: 409 while the run is in progress.
    """
    run, _agent = load_run(db, run_id, ctx, edit=True)
    if run.status in ("queued", "running"):
        raise DomainError(
            message="Stop this evaluation before deleting it.",
            error_code="EVAL_RUN_IN_PROGRESS",
            status_code=status.HTTP_409_CONFLICT,
        )
    record_audit_event(
        db=db,
        action="eval.run.delete",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="eval_run",
        resource_id=run.id,
        metadata={"dataset_id": run.dataset_id, "target": run_brief(run).target_label},
    )
    # [Cost History] LlmCall rows only reference attempts by id, so spending stays reported
    db.query(EvalResult).filter(EvalResult.run_id == run.id).delete(synchronize_session=False)
    db.delete(run)
    db.commit()


@router.get("/compare", response_model=EvalComparisonResponse, status_code=status.HTTP_200_OK)
def compare(
    ctx: ReadCtx,
    db: Db,
    base: Annotated[str, Query(max_length=36)],
    target: Annotated[str, Query(max_length=36)],
) -> EvalComparisonResponse:
    """Compares two runs of the same dataset case by case.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        base (str): Reference run UUID.
        target (str): Compared run UUID.

    Returns:
        EvalComparisonResponse: Per-case changes, regressions first.

    Raises:
        DomainError: 409 when the runs belong to different datasets.
    """
    base_run, _ = load_run(db, base, ctx, edit=False)
    target_run, _ = load_run(db, target, ctx, edit=False)
    if base_run.dataset_id != target_run.dataset_id:
        raise DomainError(
            message="Only runs of the same dataset can be compared.",
            error_code="EVAL_COMPARE_DATASETS",
            status_code=status.HTTP_409_CONFLICT,
        )
    cases = compare_runs(
        base_run, _results(db, base_run.id), target_run, _results(db, target_run.id)
    )
    return EvalComparisonResponse(
        base=run_brief(base_run),
        target=run_brief(target_run),
        same_dataset=base_run.dataset_hash == target_run.dataset_hash,
        regressions=sum(1 for c in cases if c["change"] == "regression"),
        fixed=sum(1 for c in cases if c["change"] == "fixed"),
        cases=[EvalCaseComparison(**c) for c in cases],
    )


@router.get(
    "/agents/{agent_id}/summary", response_model=EvalAgentSummary, status_code=status.HTTP_200_OK
)
def agent_summary(agent_id: str, ctx: ReadCtx, db: Db) -> EvalAgentSummary:
    """Summarizes the evaluations of an agent: its draft against its live version.

    The draft run is the latest finished run of the current draft configuration; the live
    run is the latest finished run of the live version on the same dataset content.

    Args:
        agent_id (str): Agent UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalAgentSummary: Draft and live runs, regressions and run history.
    """
    agent = load_agent(db, agent_id, ctx, edit=False)
    finished = (
        db.query(EvalRun)
        .filter(EvalRun.agent_id == agent.id, EvalRun.status == "completed")
        .order_by(EvalRun.created_at.desc())
        .limit(100)
        .all()
    )
    draft_hash = stable_hash(load_draft_config(db, agent))
    draft = next(
        (r for r in finished if r.agent_version_id is None and r.draft_hash == draft_hash), None
    )
    live = (
        next(
            (
                r
                for r in finished
                if r.agent_version_id == agent.active_version_id
                and r.dataset_hash == draft.dataset_hash
            ),
            None,
        )
        if draft is not None and agent.active_version_id
        else None
    )
    regressions = None
    if draft is not None and live is not None:
        cases = compare_runs(live, _results(db, live.id), draft, _results(db, draft.id))
        regressions = sum(1 for c in cases if c["change"] == "regression")
    names = user_names(db, [r.created_by for r in finished])
    return EvalAgentSummary(
        draft=run_brief(draft, names) if draft else None,
        live=run_brief(live, names) if live else None,
        regressions=regressions,
        history=[run_brief(r, names) for r in finished[:30]],
    )
