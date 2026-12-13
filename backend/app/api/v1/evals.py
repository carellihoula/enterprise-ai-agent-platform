"""API endpoints for golden datasets: their settings, criteria and cases.

Runs, comparisons and agent summaries live in ``eval_runs``. Every change to the cases or
criteria bumps the dataset revision.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.agents import can_modify_agent, can_view_agent
from app.api.v1.eval_common import load_agent, load_dataset, run_brief
from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.models.entities import Agent
from app.models.eval_schemas import (
    EvalCaseImportRequest,
    EvalCaseInput,
    EvalCaseResponse,
    EvalCriterion,
    EvalDatasetCreate,
    EvalDatasetDetail,
    EvalDatasetInput,
    EvalDatasetResponse,
    EvalJudgeConfig,
)
from app.models.evals import EvalCase, EvalDataset, EvalRun
from app.services.evals.datasets import apply_case, bump_revision, case_dict, ordered_cases

router = APIRouter(prefix="/evals", tags=["Evaluations"])

ReadCtx = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))]
WriteCtx = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))]
Db = Annotated[Session, Depends(get_db)]


def _latest_runs(db: Session, dataset_ids: list[str]) -> dict[str, EvalRun]:
    """Loads the latest run of each dataset.

    Args:
        db (Session): Database session.
        dataset_ids (list[str]): Dataset UUIDs.

    Returns:
        dict[str, EvalRun]: Latest run by dataset id.
    """
    if not dataset_ids:
        return {}
    runs = (
        db.query(EvalRun)
        .filter(EvalRun.dataset_id.in_(dataset_ids))
        .order_by(EvalRun.created_at.desc())
        .all()
    )
    latest: dict[str, EvalRun] = {}
    for run in runs:
        latest.setdefault(run.dataset_id, run)
    return latest


def _dataset_response(
    dataset: EvalDataset,
    agent: Agent,
    case_count: int,
    last_run: EvalRun | None,
    ctx: AuthContext,
) -> EvalDatasetResponse:
    """Builds the summary view of a dataset.

    Args:
        dataset (EvalDataset): Dataset.
        agent (Agent): Its agent.
        case_count (int): Number of cases.
        last_run (EvalRun | None): Latest run.
        ctx (AuthContext): Caller context.

    Returns:
        EvalDatasetResponse: Summary view.
    """
    return EvalDatasetResponse(
        id=dataset.id,
        agent_id=agent.id,
        agent_name=agent.name,
        name=dataset.name,
        description=dataset.description,
        criteria=[EvalCriterion.model_validate(item) for item in dataset.criteria or []],
        judge=EvalJudgeConfig.model_validate(dataset.judge) if dataset.judge else None,
        repetitions=dataset.repetitions,
        allow_side_effect_tools=dataset.allow_side_effect_tools,
        revision=dataset.revision,
        case_count=case_count,
        last_run=run_brief(last_run) if last_run else None,
        can_edit=can_modify_agent(agent, ctx),
        updated_at=dataset.updated_at,
    )


def _detail(db: Session, dataset: EvalDataset, agent: Agent, ctx: AuthContext) -> EvalDatasetDetail:
    """Builds the full view of a dataset, with its cases and a cost estimate.

    Args:
        db (Session): Database session.
        dataset (EvalDataset): Dataset.
        agent (Agent): Its agent.
        ctx (AuthContext): Caller context.

    Returns:
        EvalDatasetDetail: Full view.
    """
    cases = ordered_cases(db, dataset.id)
    last_run = _latest_runs(db, [dataset.id]).get(dataset.id)
    base = _dataset_response(dataset, agent, len(cases), last_run, ctx)
    cost_per_attempt: float | None = None
    finished = (
        db.query(EvalRun)
        .filter(EvalRun.dataset_id == dataset.id, EvalRun.status == "completed")
        .order_by(EvalRun.created_at.desc())
        .first()
    )
    if finished is not None:
        cost = (finished.summary or {}).get("cost_usd")
        attempts = (finished.summary or {}).get("attempts") or 0
        if cost is not None and attempts:
            cost_per_attempt = float(cost) / attempts
    return EvalDatasetDetail(
        **base.model_dump(),
        cases=[EvalCaseResponse.model_validate(case_dict(case)) for case in cases],
        cost_per_attempt_usd=cost_per_attempt,
    )


@router.get("/datasets", response_model=list[EvalDatasetResponse], status_code=status.HTTP_200_OK)
def list_datasets(
    ctx: ReadCtx,
    db: Db,
    agent_id: Annotated[str | None, Query(max_length=36)] = None,
) -> list[EvalDatasetResponse]:
    """Lists the datasets of the agents the caller can see, newest change first.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        agent_id (str | None, optional): Only the datasets of this agent. Defaults to None.

    Returns:
        list[EvalDatasetResponse]: Datasets with their latest run.
    """
    query = db.query(EvalDataset).filter(EvalDataset.workspace_id == ctx.workspace_id)
    if agent_id:
        query = query.filter(EvalDataset.agent_id == agent_id)
    datasets = query.order_by(EvalDataset.updated_at.desc()).all()
    agent_ids = list({d.agent_id for d in datasets})
    agents = {a.id: a for a in db.query(Agent).filter(Agent.id.in_(agent_ids)).all()}
    visible = {aid: a for aid, a in agents.items() if can_view_agent(db, a, ctx)}
    datasets = [d for d in datasets if d.agent_id in visible]
    counts = dict(
        db.query(EvalCase.dataset_id, func.count(EvalCase.id))
        .filter(EvalCase.dataset_id.in_([d.id for d in datasets]))
        .group_by(EvalCase.dataset_id)
        .all()
    )
    latest = _latest_runs(db, [d.id for d in datasets])
    return [
        _dataset_response(d, visible[d.agent_id], int(counts.get(d.id, 0)), latest.get(d.id), ctx)
        for d in datasets
    ]


@router.post("/datasets", response_model=EvalDatasetDetail, status_code=status.HTTP_201_CREATED)
def create_dataset(payload: EvalDatasetCreate, ctx: WriteCtx, db: Db) -> EvalDatasetDetail:
    """Creates a dataset for an agent.

    Args:
        payload (EvalDatasetCreate): Dataset settings.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalDatasetDetail: Created dataset.
    """
    agent = load_agent(db, payload.agent_id, ctx, edit=True)
    dataset = EvalDataset(
        workspace_id=ctx.workspace_id,
        agent_id=agent.id,
        name=payload.name.strip(),
        description=payload.description,
        criteria=[c.model_dump() for c in payload.criteria],
        judge=payload.judge.model_dump() if payload.judge else None,
        repetitions=payload.repetitions,
        allow_side_effect_tools=payload.allow_side_effect_tools,
        created_by=ctx.user_id,
    )
    db.add(dataset)
    db.flush()
    record_audit_event(
        db=db,
        action="eval.dataset.create",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="eval_dataset",
        resource_id=dataset.id,
        metadata={"agent_id": agent.id, "name": dataset.name},
    )
    db.commit()
    db.refresh(dataset)
    return _detail(db, dataset, agent, ctx)


@router.get(
    "/datasets/{dataset_id}", response_model=EvalDatasetDetail, status_code=status.HTTP_200_OK
)
def get_dataset(dataset_id: str, ctx: ReadCtx, db: Db) -> EvalDatasetDetail:
    """Returns a dataset with its cases.

    Args:
        dataset_id (str): Dataset UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalDatasetDetail: Dataset.
    """
    dataset, agent = load_dataset(db, dataset_id, ctx, edit=False)
    return _detail(db, dataset, agent, ctx)


@router.put(
    "/datasets/{dataset_id}", response_model=EvalDatasetDetail, status_code=status.HTTP_200_OK
)
def update_dataset(
    dataset_id: str, payload: EvalDatasetInput, ctx: WriteCtx, db: Db
) -> EvalDatasetDetail:
    """Updates the settings and criteria of a dataset.

    Args:
        dataset_id (str): Dataset UUID.
        payload (EvalDatasetInput): New settings.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalDatasetDetail: Updated dataset.
    """
    dataset, agent = load_dataset(db, dataset_id, ctx, edit=True)
    criteria = [c.model_dump() for c in payload.criteria]
    if criteria != (dataset.criteria or []):
        bump_revision(dataset)
    dataset.name = payload.name.strip()
    dataset.description = payload.description
    dataset.criteria = criteria
    dataset.judge = payload.judge.model_dump() if payload.judge else None
    dataset.repetitions = payload.repetitions
    dataset.allow_side_effect_tools = payload.allow_side_effect_tools
    db.commit()
    db.refresh(dataset)
    return _detail(db, dataset, agent, ctx)


@router.delete("/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(dataset_id: str, ctx: WriteCtx, db: Db) -> None:
    """Deletes a dataset with its cases and runs.

    Args:
        dataset_id (str): Dataset UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Raises:
        DomainError: 409 while one of its runs is in progress.
    """
    dataset, _agent = load_dataset(db, dataset_id, ctx, edit=True)
    busy = (
        db.query(EvalRun.id)
        .filter(EvalRun.dataset_id == dataset.id, EvalRun.status.in_(("queued", "running")))
        .first()
    )
    if busy is not None:
        raise DomainError(
            message="Stop the evaluation in progress before deleting this dataset.",
            error_code="EVAL_RUN_IN_PROGRESS",
            status_code=status.HTTP_409_CONFLICT,
        )
    record_audit_event(
        db=db,
        action="eval.dataset.delete",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="eval_dataset",
        resource_id=dataset.id,
        metadata={"agent_id": dataset.agent_id, "name": dataset.name},
    )
    db.delete(dataset)
    db.commit()


def _next_position(db: Session, dataset_id: str) -> int:
    """Returns the position after the last case of a dataset.

    Args:
        db (Session): Database session.
        dataset_id (str): Dataset UUID.

    Returns:
        int: Next position.
    """
    current = (
        db.query(func.max(EvalCase.position)).filter(EvalCase.dataset_id == dataset_id).scalar()
    )
    return int(current) + 1 if current is not None else 0


@router.post(
    "/datasets/{dataset_id}/cases",
    response_model=EvalCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_case(dataset_id: str, payload: EvalCaseInput, ctx: WriteCtx, db: Db) -> EvalCaseResponse:
    """Adds a case at the end of a dataset.

    Args:
        dataset_id (str): Dataset UUID.
        payload (EvalCaseInput): Case.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalCaseResponse: Created case.
    """
    dataset, _agent = load_dataset(db, dataset_id, ctx, edit=True)
    case = EvalCase(dataset_id=dataset.id, position=_next_position(db, dataset.id))
    apply_case(case, payload)
    db.add(case)
    bump_revision(dataset)
    db.commit()
    db.refresh(case)
    return EvalCaseResponse.model_validate(case_dict(case))


@router.post(
    "/datasets/{dataset_id}/cases/import",
    response_model=EvalDatasetDetail,
    status_code=status.HTTP_201_CREATED,
)
def import_cases(
    dataset_id: str, payload: EvalCaseImportRequest, ctx: WriteCtx, db: Db
) -> EvalDatasetDetail:
    """Appends several cases at once (CSV or JSONL import).

    Args:
        dataset_id (str): Dataset UUID.
        payload (EvalCaseImportRequest): Cases.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalDatasetDetail: Dataset with the new cases.
    """
    dataset, agent = load_dataset(db, dataset_id, ctx, edit=True)
    position = _next_position(db, dataset.id)
    for offset, item in enumerate(payload.cases):
        case = EvalCase(dataset_id=dataset.id, position=position + offset)
        apply_case(case, item.model_copy(update={"source": item.source or "import"}))
        db.add(case)
    bump_revision(dataset)
    db.commit()
    db.refresh(dataset)
    return _detail(db, dataset, agent, ctx)


def _load_case(db: Session, dataset: EvalDataset, case_id: str) -> EvalCase:
    """Loads a case of a dataset.

    Args:
        db (Session): Database session.
        dataset (EvalDataset): Dataset.
        case_id (str): Case UUID.

    Returns:
        EvalCase: Case.

    Raises:
        DomainError: 404 when the case is not in the dataset.
    """
    case = (
        db.query(EvalCase).filter(EvalCase.id == case_id, EvalCase.dataset_id == dataset.id).first()
    )
    if case is None:
        raise DomainError(
            message=f"Case '{case_id}' not found",
            error_code="EVAL_CASE_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return case


@router.put(
    "/datasets/{dataset_id}/cases/{case_id}",
    response_model=EvalCaseResponse,
    status_code=status.HTTP_200_OK,
)
def update_case(
    dataset_id: str, case_id: str, payload: EvalCaseInput, ctx: WriteCtx, db: Db
) -> EvalCaseResponse:
    """Replaces a case.

    Args:
        dataset_id (str): Dataset UUID.
        case_id (str): Case UUID.
        payload (EvalCaseInput): New content.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        EvalCaseResponse: Updated case.
    """
    dataset, _agent = load_dataset(db, dataset_id, ctx, edit=True)
    case = _load_case(db, dataset, case_id)
    apply_case(case, payload.model_copy(update={"source": None}))
    bump_revision(dataset)
    db.commit()
    db.refresh(case)
    return EvalCaseResponse.model_validate(case_dict(case))


@router.delete("/datasets/{dataset_id}/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(dataset_id: str, case_id: str, ctx: WriteCtx, db: Db) -> None:
    """Deletes a case; past runs keep their frozen copy of it.

    Args:
        dataset_id (str): Dataset UUID.
        case_id (str): Case UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.
    """
    dataset, _agent = load_dataset(db, dataset_id, ctx, edit=True)
    db.delete(_load_case(db, dataset, case_id))
    bump_revision(dataset)
    db.commit()
