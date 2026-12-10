"""API endpoints for agent versioning: history, publish, compare, roll back and restore.

Every endpoint is reserved to editors of the agent (workspace admins and its creator), like
editing the agent itself.
"""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.v1.agents import can_modify_agent
from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.models.auth import User
from app.models.entities import Agent
from app.models.version_schemas import (
    VersionDetailResponse,
    VersionListResponse,
    VersionMetricsResponse,
    VersionPublishRequest,
    VersionRestoreResponse,
    VersionSkillResponse,
    VersionSubagentResponse,
    VersionSummaryResponse,
)
from app.models.versions import AgentVersion
from app.services.agent_versions import (
    activate_version,
    find_version,
    list_versions,
    load_draft_config,
    publish_version,
    restore_to_draft,
    stable_hash,
    version_metrics,
    version_states,
)
from app.services.skills import load_agent_skills
from app.services.subagents import load_agent_subagents

router = APIRouter(prefix="/agents/{agent_id}", tags=["Agent Versions"])

_DRAFT_REF = "draft"


def _editable_agent(db: Session, agent_id: str, ctx: AuthContext) -> Agent:
    """Loads an agent of the caller's workspace that the caller may edit.

    Args:
        db (Session): Database session.
        agent_id (str): Agent UUID.
        ctx (AuthContext): Caller context.

    Returns:
        Agent: The agent.

    Raises:
        DomainError: 404 when the agent is not in the workspace, 403 when the caller cannot
            edit it.
    """
    agent = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == ctx.workspace_id).first()
    )
    if agent is None:
        raise DomainError(
            message=f"Agent '{agent_id}' not found",
            error_code="AGENT_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not can_modify_agent(agent, ctx):
        raise DomainError(
            message="Only workspace admins or the agent creator can manage its versions.",
            error_code="VERSION_FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return agent


def _user_names(db: Session, user_ids: list[str | None]) -> dict[str, str]:
    """Loads display names (full name, else email) of publishers.

    Args:
        db (Session): Database session.
        user_ids (list[str | None]): User UUIDs.

    Returns:
        dict[str, str]: Display name by user id.
    """
    clean_ids = list({uid for uid in user_ids if uid})
    if not clean_ids:
        return {}
    rows = db.query(User.id, User.full_name, User.email).filter(User.id.in_(clean_ids)).all()
    return {uid: full_name or email for uid, full_name, email in rows}


def _audit(db: Session, ctx: AuthContext, action: str, agent: Agent, version: AgentVersion) -> None:
    """Records a versioning action in the audit log.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        action (str): Audit action name.
        agent (Agent): Agent concerned.
        version (AgentVersion): Version concerned.
    """
    record_audit_event(
        db=db,
        action=action,
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="agent",
        resource_id=agent.id,
        metadata={"version_id": version.id, "number": version.number, "name": agent.name},
    )


def _list_response(db: Session, agent: Agent) -> VersionListResponse:
    """Builds the version history of an agent with usage metrics.

    Args:
        db (Session): Database session.
        agent (Agent): Agent.

    Returns:
        VersionListResponse: History and publication state.
    """
    versions = list_versions(db, agent.id)
    metrics = version_metrics(db, agent.id)
    names = _user_names(db, [v.created_by for v in versions])
    draft = load_draft_config(db, agent)
    state = version_states(
        db, [agent], {agent.id: draft["skill_ids"]}, {agent.id: draft["subagent_ids"]}
    )[agent.id]
    return VersionListResponse(
        active_version_id=state.active_version_id,
        active_version_number=state.active_version_number,
        has_unpublished_changes=state.has_unpublished_changes,
        versions=[
            VersionSummaryResponse(
                id=v.id,
                number=v.number,
                note=v.note,
                created_at=v.created_at,
                created_by_name=names.get(v.created_by or ""),
                content_hash=v.content_hash,
                is_active=v.id == agent.active_version_id,
                metrics=VersionMetricsResponse(
                    runs=metrics[v.id].runs,
                    conversations=metrics[v.id].conversations,
                    failed_runs=metrics[v.id].failed_runs,
                    cost_usd=float(metrics[v.id].cost_usd),
                )
                if v.id in metrics
                else VersionMetricsResponse(),
            )
            for v in versions
        ],
    )


def _draft_subagent_pins(db: Session, agent: Agent) -> list[VersionSubagentResponse]:
    """Lists the sub-agents of a draft with the version publishing would pin.

    Args:
        db (Session): Database session.
        agent (Agent): Agent draft.

    Returns:
        list[VersionSubagentResponse]: Sub-agents with their active version, if any.
    """
    subagents = load_agent_subagents(db, agent)
    active_ids = [sub.active_version_id for sub in subagents if sub.active_version_id]
    numbers = (
        dict(
            db.query(AgentVersion.id, AgentVersion.number)
            .filter(AgentVersion.id.in_(active_ids))
            .all()
        )
        if active_ids
        else {}
    )
    return [
        VersionSubagentResponse(
            id=sub.id,
            name=sub.name,
            version_id=sub.active_version_id,
            number=numbers.get(sub.active_version_id or ""),
        )
        for sub in subagents
    ]


@router.get("/versions", response_model=VersionListResponse, status_code=status.HTTP_200_OK)
def get_versions(
    agent_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VersionListResponse:
    """Lists the published versions of an agent, newest first, with their usage.

    Args:
        agent_id (str): Agent UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VersionListResponse: History and publication state.
    """
    return _list_response(db, _editable_agent(db, agent_id, ctx))


@router.post(
    "/versions", response_model=VersionSummaryResponse, status_code=status.HTTP_201_CREATED
)
def publish(
    agent_id: str,
    payload: VersionPublishRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VersionSummaryResponse:
    """Publishes the agent draft as a new version and serves it to chat traffic.

    Args:
        agent_id (str): Agent UUID.
        payload (VersionPublishRequest): Optional release note.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VersionSummaryResponse: The new active version.
    """
    agent = _editable_agent(db, agent_id, ctx)
    version = publish_version(db, agent, ctx.user_id, payload.note)
    _audit(db, ctx, "agent.version.publish", agent, version)
    db.commit()
    return VersionSummaryResponse(
        id=version.id,
        number=version.number,
        note=version.note,
        created_at=version.created_at,
        created_by_name=_user_names(db, [ctx.user_id]).get(ctx.user_id),
        content_hash=version.content_hash,
        is_active=True,
        metrics=VersionMetricsResponse(),
    )


@router.get("/versions/{ref}", response_model=VersionDetailResponse, status_code=status.HTTP_200_OK)
def get_version(
    agent_id: str,
    ref: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VersionDetailResponse:
    """Returns the full configuration of a version (UUID, ``3`` or ``v3``) or of the draft.

    Args:
        agent_id (str): Agent UUID.
        ref (str): Version reference, or ``draft``.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VersionDetailResponse: Configuration, skills and sub-agents.
    """
    agent = _editable_agent(db, agent_id, ctx)
    if ref.strip().lower() == _DRAFT_REF:
        return VersionDetailResponse(
            config=load_draft_config(db, agent),
            skills=[
                VersionSkillResponse(
                    name=skill.name,
                    description=skill.description,
                    content_hash=stable_hash(asdict(skill)),
                )
                for skill in load_agent_skills(db, agent)
            ],
            subagents=_draft_subagent_pins(db, agent),
        )
    version = find_version(db, agent, ref)
    snapshot = version.snapshot
    return VersionDetailResponse(
        id=version.id,
        number=version.number,
        note=version.note,
        created_at=version.created_at,
        created_by_name=_user_names(db, [version.created_by]).get(version.created_by or ""),
        content_hash=version.content_hash,
        config=snapshot.get("config", {}),
        skills=[
            VersionSkillResponse(
                name=str(skill.get("name", "")),
                description=str(skill.get("description", "")),
                content_hash=stable_hash(skill),
            )
            for skill in snapshot.get("skills", [])
        ],
        subagents=[
            VersionSubagentResponse(
                id=pin["id"],
                name=str(pin.get("name", "")),
                version_id=pin.get("version_id"),
                number=pin.get("number"),
            )
            for pin in snapshot.get("subagents", [])
        ],
    )


@router.post(
    "/versions/{ref}/activate", response_model=VersionListResponse, status_code=status.HTTP_200_OK
)
def activate(
    agent_id: str,
    ref: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VersionListResponse:
    """Serves another version to chat traffic: a rollback, or a roll forward after one.

    Args:
        agent_id (str): Agent UUID.
        ref (str): Version reference.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VersionListResponse: Updated history.
    """
    agent = _editable_agent(db, agent_id, ctx)
    version = find_version(db, agent, ref)
    activate_version(agent, version)
    _audit(db, ctx, "agent.version.activate", agent, version)
    db.commit()
    return _list_response(db, agent)


@router.post(
    "/versions/{ref}/restore", response_model=VersionRestoreResponse, status_code=status.HTTP_200_OK
)
def restore(
    agent_id: str,
    ref: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VersionRestoreResponse:
    """Copies a version's configuration into the draft, to rework it before publishing.

    Args:
        agent_id (str): Agent UUID.
        ref (str): Version reference.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VersionRestoreResponse: Restored version number and warnings.
    """
    agent = _editable_agent(db, agent_id, ctx)
    version = find_version(db, agent, ref)
    warnings = restore_to_draft(db, agent, version)
    _audit(db, ctx, "agent.version.restore", agent, version)
    db.commit()
    return VersionRestoreResponse(restored_number=version.number, warnings=warnings)


@router.post(
    "/draft/discard", response_model=VersionRestoreResponse, status_code=status.HTTP_200_OK
)
def discard_draft(
    agent_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VersionRestoreResponse:
    """Throws away unpublished draft changes by restoring the active version.

    Args:
        agent_id (str): Agent UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VersionRestoreResponse: Restored version number and warnings.

    Raises:
        DomainError: 409 when the agent was never published.
    """
    agent = _editable_agent(db, agent_id, ctx)
    if not agent.active_version_id:
        raise DomainError(
            message="This agent has no published version to go back to.",
            error_code="VERSION_NOT_PUBLISHED",
            status_code=status.HTTP_409_CONFLICT,
        )
    version = find_version(db, agent, agent.active_version_id)
    warnings = restore_to_draft(db, agent, version)
    _audit(db, ctx, "agent.draft.discard", agent, version)
    db.commit()
    return VersionRestoreResponse(restored_number=version.number, warnings=warnings)
