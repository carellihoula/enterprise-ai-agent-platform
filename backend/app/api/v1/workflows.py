"""API endpoints for workflows: agent chains drawn on a canvas, and their runs.

Workflows are shared by the whole workspace: builders edit them, and anyone allowed to chat
can run them. A run executes in the background with the access of the person who launched it,
so every step's agent must be visible to that person and published.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.v1.agents import can_view_agent
from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.core.rate_limit import get_client_ip
from app.models.entities import Agent
from app.models.workflow_schemas import (
    WorkflowCreate,
    WorkflowDetail,
    WorkflowGraph,
    WorkflowRunBrief,
    WorkflowRunCreate,
    WorkflowRunDetail,
    WorkflowSummary,
    WorkflowUpdate,
)
from app.models.workflows import Workflow, WorkflowRun
from app.services.workflows.graph import read_chain
from app.services.workflows.runner import ACTIVE_STATUSES, start_run

router = APIRouter(prefix="/workflows", tags=["Workflows"])

ReadCtx = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))]
WriteCtx = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))]
RunCtx = Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))]
Db = Annotated[Session, Depends(get_db)]

HISTORY_SIZE = 20
INPUT_PREVIEW = 200


def _default_graph() -> dict[str, Any]:
    """Returns the graph of a new workflow: a Start linked to an End.

    Returns:
        dict[str, Any]: Graph with two nodes and one edge.
    """
    return {
        "nodes": [
            {"id": "start", "type": "start", "position": {"x": 0, "y": 0}, "data": {}},
            {"id": "end", "type": "end", "position": {"x": 0, "y": 240}, "data": {}},
        ],
        "edges": [{"id": "start-end", "source": "start", "target": "end"}],
    }


def _brief(run: WorkflowRun) -> WorkflowRunBrief:
    """Builds the history entry of a run.

    Args:
        run (WorkflowRun): Run row.

    Returns:
        WorkflowRunBrief: Run status with the start of its input.
    """
    return WorkflowRunBrief(
        id=run.id,
        status=run.status,
        input=run.input[:INPUT_PREVIEW],
        error=run.error,
        created_at=run.created_at,
        finished_at=run.finished_at,
    )


def _last_run(db: Session, workflow_id: str) -> WorkflowRun | None:
    """Returns the latest run of a workflow.

    Args:
        db (Session): Database session.
        workflow_id (str): Workflow UUID.

    Returns:
        WorkflowRun | None: Latest run, if any.
    """
    return (
        db.query(WorkflowRun)
        .filter(WorkflowRun.workflow_id == workflow_id)
        .order_by(WorkflowRun.created_at.desc())
        .first()
    )


def _summary_fields(db: Session, workflow: Workflow) -> dict[str, Any]:
    """Computes the fields shared by the list and detail responses.

    Args:
        db (Session): Database session.
        workflow (Workflow): Workflow row.

    Returns:
        dict[str, Any]: Summary fields, plus the chain issues under ``issues``.
    """
    chain = read_chain(workflow.graph)
    last = _last_run(db, workflow.id)
    return {
        "id": workflow.id,
        "name": workflow.name,
        "description": workflow.description,
        "step_count": len(chain.steps),
        "runnable": not chain.issues,
        "last_run": _brief(last) if last else None,
        "updated_at": workflow.updated_at,
        "issues": chain.issues,
    }


def _detail(db: Session, workflow: Workflow) -> WorkflowDetail:
    """Builds the full response of a workflow.

    Args:
        db (Session): Database session.
        workflow (Workflow): Workflow row.

    Returns:
        WorkflowDetail: Workflow with its graph and issues.
    """
    return WorkflowDetail(
        **_summary_fields(db, workflow), graph=WorkflowGraph.model_validate(workflow.graph)
    )


def _load(db: Session, ctx: AuthContext, workflow_id: str) -> Workflow:
    """Loads a workflow of the caller's workspace.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller.
        workflow_id (str): Workflow UUID.

    Returns:
        Workflow: The workflow.

    Raises:
        DomainError: 404 when it does not exist in the workspace.
    """
    workflow = (
        db.query(Workflow)
        .filter(Workflow.id == workflow_id, Workflow.workspace_id == ctx.workspace_id)
        .first()
    )
    if workflow is None:
        raise DomainError("Workflow not found.", error_code="WORKFLOW_NOT_FOUND", status_code=404)
    return workflow


def _check_agents(db: Session, ctx: AuthContext, graph: WorkflowGraph) -> None:
    """Refuses a graph that uses an agent the caller cannot see.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller.
        graph (WorkflowGraph): Submitted graph.

    Raises:
        DomainError: 422 when a node names an unknown or hidden agent.
    """
    ids = {
        node.data.agent_id for node in graph.nodes if node.type == "agent" and node.data.agent_id
    }
    if not ids:
        return
    agents = db.query(Agent).filter(Agent.id.in_(ids), Agent.workspace_id == ctx.workspace_id).all()
    visible = {agent.id for agent in agents if can_view_agent(db, agent, ctx)}
    if visible != ids:
        raise DomainError(
            "A step uses an agent that does not exist or is not shared with you.",
            error_code="WORKFLOW_AGENT_UNAVAILABLE",
            status_code=422,
        )


@router.get("", response_model=list[WorkflowSummary], status_code=status.HTTP_200_OK)
def list_workflows(ctx: ReadCtx, db: Db) -> list[WorkflowSummary]:
    """Lists the workflows of the workspace, most recently changed first.

    Args:
        ctx (ReadCtx): Caller.
        db (Db): Database session.

    Returns:
        list[WorkflowSummary]: Workflows with their step count and latest run.
    """
    rows = (
        db.query(Workflow)
        .filter(Workflow.workspace_id == ctx.workspace_id)
        .order_by(Workflow.updated_at.desc())
        .all()
    )
    return [WorkflowSummary(**_summary_fields(db, row)) for row in rows]


@router.post("", response_model=WorkflowDetail, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate, request: Request, ctx: WriteCtx, db: Db
) -> WorkflowDetail:
    """Creates a workflow, by default with a Start linked to an End.

    Args:
        payload (WorkflowCreate): Name, description and optional graph.
        request (Request): Incoming request, for the audit IP.
        ctx (WriteCtx): Caller.
        db (Db): Database session.

    Returns:
        WorkflowDetail: The created workflow.
    """
    if payload.graph is not None:
        _check_agents(db, ctx, payload.graph)
    workflow = Workflow(
        workspace_id=ctx.workspace_id,
        name=payload.name.strip(),
        description=payload.description,
        graph=payload.graph.model_dump() if payload.graph else _default_graph(),
        created_by=ctx.user_id,
    )
    db.add(workflow)
    db.flush()
    record_audit_event(
        db=db,
        action="workflow.create",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="workflow",
        resource_id=workflow.id,
        metadata={"name": workflow.name},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(workflow)
    return _detail(db, workflow)


@router.get("/{workflow_id}", response_model=WorkflowDetail, status_code=status.HTTP_200_OK)
def get_workflow(workflow_id: str, ctx: ReadCtx, db: Db) -> WorkflowDetail:
    """Returns a workflow with its graph.

    Args:
        workflow_id (str): Workflow UUID.
        ctx (ReadCtx): Caller.
        db (Db): Database session.

    Returns:
        WorkflowDetail: The workflow.
    """
    return _detail(db, _load(db, ctx, workflow_id))


@router.put("/{workflow_id}", response_model=WorkflowDetail, status_code=status.HTTP_200_OK)
def update_workflow(
    workflow_id: str, payload: WorkflowUpdate, request: Request, ctx: WriteCtx, db: Db
) -> WorkflowDetail:
    """Changes the name, description or graph of a workflow.

    Args:
        workflow_id (str): Workflow UUID.
        payload (WorkflowUpdate): Fields to change.
        request (Request): Incoming request, for the audit IP.
        ctx (WriteCtx): Caller.
        db (Db): Database session.

    Returns:
        WorkflowDetail: The updated workflow.
    """
    workflow = _load(db, ctx, workflow_id)
    changed: list[str] = []
    if payload.name is not None:
        workflow.name = payload.name.strip()
        changed.append("name")
    if "description" in payload.model_fields_set:
        workflow.description = payload.description
        changed.append("description")
    if payload.graph is not None:
        _check_agents(db, ctx, payload.graph)
        workflow.graph = payload.graph.model_dump()
        changed.append("graph")
    if changed:
        record_audit_event(
            db=db,
            action="workflow.update",
            workspace_id=ctx.workspace_id,
            actor_user_id=ctx.user_id,
            resource_type="workflow",
            resource_id=workflow.id,
            metadata={"name": workflow.name, "changed": changed},
            ip_address=get_client_ip(request),
        )
        db.commit()
        db.refresh(workflow)
    return _detail(db, workflow)


@router.delete("/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: str, request: Request, ctx: WriteCtx, db: Db) -> None:
    """Deletes a workflow and its run history; a run in progress stops at its next step.

    Args:
        workflow_id (str): Workflow UUID.
        request (Request): Incoming request, for the audit IP.
        ctx (WriteCtx): Caller.
        db (Db): Database session.
    """
    workflow = _load(db, ctx, workflow_id)
    record_audit_event(
        db=db,
        action="workflow.delete",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="workflow",
        resource_id=workflow.id,
        metadata={"name": workflow.name},
        ip_address=get_client_ip(request),
    )
    db.query(WorkflowRun).filter(WorkflowRun.workflow_id == workflow.id).delete()
    db.delete(workflow)
    db.commit()


def _frozen_steps(db: Session, ctx: AuthContext, workflow: Workflow) -> list[dict[str, Any]]:
    """Checks that the chain can run for the caller and freezes it for the run.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Launching user.
        workflow (Workflow): Workflow to run.

    Returns:
        list[dict[str, Any]]: Pending steps with their agent, prompt and the node ids they
            wait for (``input`` for the run input).

    Raises:
        DomainError: 422 when the chain is incomplete, or a step's agent is hidden from the
            caller or not published.
    """
    chain = read_chain(workflow.graph)
    if chain.issues:
        raise DomainError(chain.issues[0], error_code="WORKFLOW_NOT_RUNNABLE", status_code=422)
    steps: list[dict[str, Any]] = []
    for number, step in enumerate(chain.steps, start=1):
        agent = (
            db.query(Agent)
            .filter(Agent.id == step.agent_id, Agent.workspace_id == ctx.workspace_id)
            .first()
        )
        if agent is None or not can_view_agent(db, agent, ctx):
            raise DomainError(
                f"Step {number}: its agent no longer exists or is not shared with you.",
                error_code="WORKFLOW_AGENT_UNAVAILABLE",
                status_code=422,
            )
        if agent.active_version_id is None:
            raise DomainError(
                f"Step {number}: publish the agent {agent.name} before running the workflow.",
                error_code="AGENT_NOT_PUBLISHED",
                status_code=422,
            )
        steps.append(
            {
                "node_id": step.node_id,
                "agent_id": agent.id,
                "agent_name": agent.name,
                "prompt": step.prompt,
                "number": number,
                # [Graph] The Start id stands for the run input, like in the chain
                "after": ["input" if node == chain.start_id else node for node in step.after],
                "wave": step.wave,
                "feeds_result": step.node_id in chain.result_from,
                "status": "pending",
            }
        )
    return steps


@router.post(
    "/{workflow_id}/runs", response_model=WorkflowRunDetail, status_code=status.HTTP_202_ACCEPTED
)
def launch_run(
    workflow_id: str, payload: WorkflowRunCreate, request: Request, ctx: RunCtx, db: Db
) -> WorkflowRunDetail:
    """Starts a run of the workflow on an input; it executes in the background.

    Args:
        workflow_id (str): Workflow UUID.
        payload (WorkflowRunCreate): Input of the first step.
        request (Request): Incoming request, for the audit IP.
        ctx (RunCtx): Launching user.
        db (Db): Database session.

    Returns:
        WorkflowRunDetail: The queued run.

    Raises:
        DomainError: 409 when a run of this workflow is already in progress.
    """
    workflow = _load(db, ctx, workflow_id)
    busy = (
        db.query(WorkflowRun.id)
        .filter(WorkflowRun.workflow_id == workflow.id, WorkflowRun.status.in_(ACTIVE_STATUSES))
        .first()
    )
    if busy is not None:
        raise DomainError(
            "This workflow is already running. Wait for it to finish or stop it.",
            error_code="WORKFLOW_BUSY",
            status_code=409,
        )
    run = WorkflowRun(
        workspace_id=ctx.workspace_id,
        workflow_id=workflow.id,
        status="queued",
        input=payload.input,
        steps=_frozen_steps(db, ctx, workflow),
        created_by=ctx.user_id,
    )
    db.add(run)
    db.flush()
    record_audit_event(
        db=db,
        action="workflow.run",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="workflow",
        resource_id=workflow.id,
        metadata={"name": workflow.name, "run_id": run.id, "steps": len(run.steps)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(run)
    start_run(run.id)
    return _run_detail(run)


def _run_detail(run: WorkflowRun) -> WorkflowRunDetail:
    """Builds the full response of a run.

    Args:
        run (WorkflowRun): Run row.

    Returns:
        WorkflowRunDetail: Run with its steps and output.
    """
    return WorkflowRunDetail(
        **_brief(run).model_dump(exclude={"input"}),
        input=run.input,
        workflow_id=run.workflow_id,
        steps=list(run.steps),
        output=run.output,
    )


def _load_run(db: Session, ctx: AuthContext, workflow_id: str, run_id: str) -> WorkflowRun:
    """Loads a run of a workflow of the caller's workspace.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller.
        workflow_id (str): Workflow UUID.
        run_id (str): Run UUID.

    Returns:
        WorkflowRun: The run.

    Raises:
        DomainError: 404 when it does not exist.
    """
    run = (
        db.query(WorkflowRun)
        .filter(
            WorkflowRun.id == run_id,
            WorkflowRun.workflow_id == workflow_id,
            WorkflowRun.workspace_id == ctx.workspace_id,
        )
        .first()
    )
    if run is None:
        raise DomainError("Run not found.", error_code="WORKFLOW_RUN_NOT_FOUND", status_code=404)
    return run


@router.get(
    "/{workflow_id}/runs", response_model=list[WorkflowRunBrief], status_code=status.HTTP_200_OK
)
def list_runs(workflow_id: str, ctx: ReadCtx, db: Db) -> list[WorkflowRunBrief]:
    """Lists the latest runs of a workflow.

    Args:
        workflow_id (str): Workflow UUID.
        ctx (ReadCtx): Caller.
        db (Db): Database session.

    Returns:
        list[WorkflowRunBrief]: Up to 20 runs, newest first.
    """
    workflow = _load(db, ctx, workflow_id)
    rows = (
        db.query(WorkflowRun)
        .filter(WorkflowRun.workflow_id == workflow.id)
        .order_by(WorkflowRun.created_at.desc())
        .limit(HISTORY_SIZE)
        .all()
    )
    return [_brief(row) for row in rows]


@router.get(
    "/{workflow_id}/runs/{run_id}",
    response_model=WorkflowRunDetail,
    status_code=status.HTTP_200_OK,
)
def get_run(workflow_id: str, run_id: str, ctx: ReadCtx, db: Db) -> WorkflowRunDetail:
    """Returns a run with each step's input and output.

    Args:
        workflow_id (str): Workflow UUID.
        run_id (str): Run UUID.
        ctx (ReadCtx): Caller.
        db (Db): Database session.

    Returns:
        WorkflowRunDetail: The run.
    """
    return _run_detail(_load_run(db, ctx, workflow_id, run_id))


@router.post(
    "/{workflow_id}/runs/{run_id}/cancel",
    response_model=WorkflowRunDetail,
    status_code=status.HTTP_200_OK,
)
def cancel_run(workflow_id: str, run_id: str, ctx: RunCtx, db: Db) -> WorkflowRunDetail:
    """Asks a run to stop; the step in progress finishes, the next ones are skipped.

    Args:
        workflow_id (str): Workflow UUID.
        run_id (str): Run UUID.
        ctx (RunCtx): Caller.
        db (Db): Database session.

    Returns:
        WorkflowRunDetail: The run, with its stop requested.
    """
    run = _load_run(db, ctx, workflow_id, run_id)
    if run.status in ACTIVE_STATUSES:
        run.cancel_requested = True
        db.commit()
        db.refresh(run)
    return _run_detail(run)
