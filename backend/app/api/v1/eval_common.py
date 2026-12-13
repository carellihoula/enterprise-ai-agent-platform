"""Access checks and response builders shared by the evaluation endpoints.

Seeing an agent's datasets and results needs access to the agent; changing a dataset or
launching a run needs the right to edit the agent, like versions.
"""

from fastapi import status
from sqlalchemy.orm import Session

from app.api.v1.agents import can_modify_agent, can_view_agent
from app.core.auth import AuthContext
from app.core.errors import DomainError
from app.models.auth import User
from app.models.entities import Agent
from app.models.eval_schemas import EvalRunBrief
from app.models.evals import EvalDataset, EvalRun


def load_agent(db: Session, agent_id: str, ctx: AuthContext, *, edit: bool) -> Agent:
    """Loads an agent of the caller's workspace and checks the caller's rights on it.

    Args:
        db (Session): Database session.
        agent_id (str): Agent UUID.
        ctx (AuthContext): Caller context.
        edit (bool): Whether the caller must be able to edit it.

    Returns:
        Agent: The agent.

    Raises:
        DomainError: 404 when it is not visible to the caller, 403 when it must be edited
            and the caller cannot.
    """
    agent = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == ctx.workspace_id).first()
    )
    if agent is None or not can_view_agent(db, agent, ctx):
        raise DomainError(
            message=f"Agent '{agent_id}' not found",
            error_code="AGENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if edit and not can_modify_agent(agent, ctx):
        raise DomainError(
            message="Only workspace admins or the agent creator can manage its evaluations.",
            error_code="EVAL_FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return agent


def load_dataset(
    db: Session, dataset_id: str, ctx: AuthContext, *, edit: bool
) -> tuple[EvalDataset, Agent]:
    """Loads a dataset of the caller's workspace with its agent, checking rights.

    Args:
        db (Session): Database session.
        dataset_id (str): Dataset UUID.
        ctx (AuthContext): Caller context.
        edit (bool): Whether the caller must be able to edit the agent.

    Returns:
        tuple[EvalDataset, Agent]: Dataset and agent.

    Raises:
        DomainError: 404 when the dataset is not visible, 403 as in ``load_agent``.
    """
    dataset = (
        db.query(EvalDataset)
        .filter(EvalDataset.id == dataset_id, EvalDataset.workspace_id == ctx.workspace_id)
        .first()
    )
    if dataset is None:
        raise DomainError(
            message=f"Dataset '{dataset_id}' not found",
            error_code="EVAL_DATASET_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return dataset, load_agent(db, dataset.agent_id, ctx, edit=edit)


def load_run(db: Session, run_id: str, ctx: AuthContext, *, edit: bool) -> tuple[EvalRun, Agent]:
    """Loads a run of the caller's workspace with its agent, checking rights.

    Args:
        db (Session): Database session.
        run_id (str): Run UUID.
        ctx (AuthContext): Caller context.
        edit (bool): Whether the caller must be able to edit the agent.

    Returns:
        tuple[EvalRun, Agent]: Run and agent.

    Raises:
        DomainError: 404 when the run is not visible, 403 as in ``load_agent``.
    """
    run = (
        db.query(EvalRun)
        .filter(EvalRun.id == run_id, EvalRun.workspace_id == ctx.workspace_id)
        .first()
    )
    if run is None:
        raise DomainError(
            message=f"Evaluation run '{run_id}' not found",
            error_code="EVAL_RUN_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return run, load_agent(db, run.agent_id, ctx, edit=edit)


def user_names(db: Session, user_ids: list[str | None]) -> dict[str, str]:
    """Loads display names (full name, else email) of users.

    Args:
        db (Session): Database session.
        user_ids (list[str | None]): User UUIDs.

    Returns:
        dict[str, str]: Name by user id.
    """
    ids = {uid for uid in user_ids if uid}
    if not ids:
        return {}
    rows = db.query(User.id, User.full_name, User.email).filter(User.id.in_(ids)).all()
    return {uid: (name or email) for uid, name, email in rows}


def run_brief(run: EvalRun, names: dict[str, str] | None = None) -> EvalRunBrief:
    """Builds the short view of a run.

    Args:
        run (EvalRun): Run.
        names (dict[str, str] | None, optional): Display names by user id. Defaults to None.

    Returns:
        EvalRunBrief: Short view.
    """
    return EvalRunBrief(
        id=run.id,
        dataset_id=run.dataset_id,
        agent_id=run.agent_id,
        target_label=f"v{run.version_number}" if run.agent_version_id else "Draft",
        agent_version_id=run.agent_version_id,
        status=run.status,
        total=run.total,
        done=run.done,
        summary=run.summary or {},
        created_by_name=(names or {}).get(run.created_by or ""),
        created_at=run.created_at,
        finished_at=run.finished_at,
    )
