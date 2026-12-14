"""API endpoints for managing Enterprise AI Agent configurations.

This module provides FastAPI routes for creating, listing, retrieving, updating, and deleting
Enterprise AI Agents, serving as the central registry for autonomous agents, knowledge bases, and tools.
"""

from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.core.security import decrypt_api_key, encrypt_api_key, mask_api_key
from app.models.agent import (
    AgentCreate,
    AgentKind,
    AgentResponse,
    AgentRunLimits,
    AgentUpdate,
    AgentVisibility,
    KnowledgeSource,
    ModelSpec,
    SubagentSettings,
)
from app.models.auth import (
    AgentGroupShare,
    AgentUserShare,
    User,
    WorkspaceGroup,
    WorkspaceGroupMember,
    WorkspaceMember,
)
from app.models.entities import Agent
from app.models.knowledge import KnowledgeBase
from app.models.skills import AgentSkill
from app.services.agent_versions import VersionState, version_states
from app.services.knowledge.ingestion import purge_knowledge_base
from app.services.skills import sync_agent_skills
from app.services.subagents import (
    SUBAGENT_KIND,
    subagent_ids_map,
    subagent_settings_of,
    sync_agent_subagents,
)

router = APIRouter(prefix="/agents", tags=["Agents"])

_VALID_VISIBILITIES: set[str] = {"private", "groups", "shared", "workspace_public"}


def _user_group_ids(db: Session, workspace_id: str, user_id: str) -> set[str]:
    """Returns the set of group IDs the user belongs to inside the active workspace."""
    rows = (
        db.query(WorkspaceGroupMember.group_id)
        .join(WorkspaceGroup, WorkspaceGroup.id == WorkspaceGroupMember.group_id)
        .filter(
            WorkspaceGroup.workspace_id == workspace_id,
            WorkspaceGroupMember.user_id == user_id,
        )
        .all()
    )
    return {row[0] for row in rows}


def _agent_group_ids_map(db: Session, agent_ids: list[str]) -> dict[str, list[str]]:
    """Loads shared group UUIDs keyed by agent ID for a batch of agents."""
    if not agent_ids:
        return {}
    rows = (
        db.query(AgentGroupShare.agent_id, AgentGroupShare.group_id)
        .filter(AgentGroupShare.agent_id.in_(agent_ids))
        .all()
    )
    mapping: dict[str, list[str]] = {}
    for agent_id, group_id in rows:
        mapping.setdefault(agent_id, []).append(group_id)
    return mapping


def _agent_user_ids_map(db: Session, agent_ids: list[str]) -> dict[str, list[str]]:
    """Loads shared user UUIDs keyed by agent ID for a batch of agents."""
    if not agent_ids:
        return {}
    rows = (
        db.query(AgentUserShare.agent_id, AgentUserShare.user_id)
        .filter(AgentUserShare.agent_id.in_(agent_ids))
        .all()
    )
    mapping: dict[str, list[str]] = {}
    for agent_id, user_id in rows:
        mapping.setdefault(agent_id, []).append(user_id)
    return mapping


def _agent_skill_ids_map(db: Session, agent_ids: list[str]) -> dict[str, list[str]]:
    """Loads attached skill UUIDs keyed by agent ID for a batch of agents.

    Args:
        db (Session): Database session.
        agent_ids (list[str]): Agent UUIDs.

    Returns:
        dict[str, list[str]]: Skill UUIDs by agent id.
    """
    if not agent_ids:
        return {}
    rows = (
        db.query(AgentSkill.agent_id, AgentSkill.skill_id)
        .filter(AgentSkill.agent_id.in_(agent_ids))
        .all()
    )
    mapping: dict[str, list[str]] = {}
    for agent_id, skill_id in rows:
        mapping.setdefault(agent_id, []).append(skill_id)
    return mapping


def _require_subagent_description(description: str | None) -> None:
    """Rejects a sub-agent without a description.

    Args:
        description (str | None): Submitted description.

    Raises:
        HTTPException: 422 when the description is empty; it is what tells the delegating
            agent when to use the sub-agent.
    """
    if not (description or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A sub-agent needs a description: it tells agents when to delegate to it.",
        )


def _ensure_unique_subagent_name(
    db: Session, workspace_id: str, name: str, exclude_id: str | None = None
) -> None:
    """Rejects a sub-agent name already used in the workspace.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID.
        name (str): Wanted name.
        exclude_id (str | None): Sub-agent being renamed, ignored in the check.

    Raises:
        HTTPException: 409 when another sub-agent has the same name; agents delegate by name.
    """
    query = db.query(Agent.id).filter(
        Agent.workspace_id == workspace_id,
        Agent.kind == SUBAGENT_KIND,
        func.lower(Agent.name) == name.strip().lower(),
    )
    if exclude_id:
        query = query.filter(Agent.id != exclude_id)
    if query.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A sub-agent named '{name.strip()}' already exists in this workspace.",
        )


def _can_access_agent(
    agent: Agent,
    ctx: AuthContext,
    user_groups: set[str],
    agent_groups: set[str],
    agent_users: set[str],
) -> bool:
    """Evaluates whether the caller can view/use an agent based on workspace and sharing rules."""
    if agent.workspace_id != ctx.workspace_id:
        return False
    if ctx.role in {"owner", "admin"} or agent.created_by == ctx.user_id:
        return True
    if agent.visibility == "workspace_public":
        return True
    if agent.visibility in {"groups", "shared"}:
        return (ctx.user_id in agent_users) or bool(user_groups & agent_groups)
    return False


def can_view_agent(db: Session, agent: Agent, ctx: AuthContext) -> bool:
    """Tells whether the caller may see an agent, under the same sharing rules as the list.

    Args:
        db (Session): Database session.
        agent (Agent): Agent.
        ctx (AuthContext): Caller context.

    Returns:
        bool: True for admins, the creator, and users the agent is shared with.
    """
    return _can_access_agent(
        agent,
        ctx,
        _user_group_ids(db, ctx.workspace_id, ctx.user_id),
        set(_agent_group_ids_map(db, [agent.id]).get(agent.id, [])),
        set(_agent_user_ids_map(db, [agent.id]).get(agent.id, [])),
    )


def can_modify_agent(agent: Agent, ctx: AuthContext) -> bool:
    """Restricts agent edits/deletions to workspace admins/owners or the agent's creator."""
    return ctx.role in {"owner", "admin"} or agent.created_by == ctx.user_id


def _sync_agent_groups(
    db: Session,
    agent_id: str,
    workspace_id: str,
    group_ids: list[str],
) -> list[str]:
    """Replaces group share links for an agent after validating groups belong to the workspace."""
    unique_ids = list(dict.fromkeys(gid.strip() for gid in group_ids if gid.strip()))
    valid_ids: list[str] = []
    if unique_ids:
        rows = (
            db.query(WorkspaceGroup.id)
            .filter(
                WorkspaceGroup.workspace_id == workspace_id,
                WorkspaceGroup.id.in_(unique_ids),
            )
            .all()
        )
        valid_ids = [r[0] for r in rows]

    db.query(AgentGroupShare).filter(AgentGroupShare.agent_id == agent_id).delete(
        synchronize_session=False
    )
    for gid in valid_ids:
        db.add(AgentGroupShare(agent_id=agent_id, group_id=gid))
    return valid_ids


def _sync_agent_users(
    db: Session,
    agent_id: str,
    workspace_id: str,
    user_ids: list[str],
) -> list[str]:
    """Replaces individual user share links for an agent after validating workspace membership."""
    unique_ids = list(dict.fromkeys(uid.strip() for uid in user_ids if uid.strip()))
    valid_ids: list[str] = []
    if unique_ids:
        rows = (
            db.query(WorkspaceMember.user_id)
            .filter(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id.in_(unique_ids),
            )
            .all()
        )
        valid_ids = [r[0] for r in rows]

    db.query(AgentUserShare).filter(AgentUserShare.agent_id == agent_id).delete(
        synchronize_session=False
    )
    for uid in valid_ids:
        db.add(AgentUserShare(agent_id=agent_id, user_id=uid))
    return valid_ids


def _creator_info_map(db: Session, user_ids: list[str | None]) -> dict[str, tuple[str | None, str]]:
    """Loads (full_name, email) tuples keyed by user ID for agent owner attribution."""
    clean_ids = list({uid for uid in user_ids if uid})
    if not clean_ids:
        return {}
    rows = db.query(User.id, User.full_name, User.email).filter(User.id.in_(clean_ids)).all()
    return {uid: (full_name, email) for uid, full_name, email in rows}


def _version_state(
    db: Session, record: Agent, skill_ids: list[str], subagent_ids: list[str]
) -> VersionState | None:
    """Computes the publication state of one agent.

    Args:
        db (Session): Database session.
        record (Agent): Agent draft.
        skill_ids (list[str]): Attached skill ids.
        subagent_ids (list[str]): Attached sub-agent ids.

    Returns:
        VersionState | None: State, or None when the agent cannot be found in the batch.
    """
    return version_states(db, [record], {record.id: skill_ids}, {record.id: subagent_ids}).get(
        record.id
    )


def _to_response(
    agent: Agent,
    shared_group_ids: list[str] | None = None,
    shared_user_ids: list[str] | None = None,
    creator_info: tuple[str | None, str] | None = None,
    skill_ids: list[str] | None = None,
    subagent_ids: list[str] | None = None,
    version_state: VersionState | None = None,
) -> AgentResponse:
    """Converts an Agent ORM entity into a public AgentResponse schema with masked credentials.

    Args:
        agent (Agent): Database ORM entity.
        shared_group_ids (list[str] | None): Groups the agent is shared with.
        shared_user_ids (list[str] | None): Users the agent is shared with.
        creator_info (tuple[str | None, str] | None): Creator name and email.
        skill_ids (list[str] | None): Skills attached to the agent.
        subagent_ids (list[str] | None): Sub-agents the agent may delegate to.
        version_state (VersionState | None): Publication state; None means never published.

    Returns:
        AgentResponse: Public response schema with masked API key credentials.
    """
    plain_key = decrypt_api_key(agent.api_key_encrypted) if agent.api_key_encrypted else None
    masked_key = mask_api_key(plain_key)

    # [Model Packaging] Synthesize nested ModelSpec schema from flattened database columns
    model_spec = ModelSpec(
        provider_id=agent.provider_id,
        model_name=agent.model_name,
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
        enable_reasoning=agent.enable_reasoning,
        reasoning_effort=cast(
            Literal["low", "medium", "high"],
            agent.reasoning_effort
            if agent.reasoning_effort in ("low", "medium", "high")
            else "medium",
        ),
        base_url=agent.base_url,
        api_key=masked_key,
    )

    # [Knowledge Formatting] Parse raw JSON dicts into validated KnowledgeSource instances
    knowledge_sources = [
        KnowledgeSource(**k) if isinstance(k, dict) else k for k in (agent.knowledge or [])
    ]

    visibility: AgentVisibility = cast(
        AgentVisibility,
        agent.visibility if agent.visibility in _VALID_VISIBILITIES else "private",
    )

    return AgentResponse(
        id=agent.id,
        created_by=agent.created_by,
        created_by_name=creator_info[0] if creator_info else None,
        created_by_email=creator_info[1] if creator_info else None,
        name=agent.name,
        description=agent.description,
        instructions=agent.instructions,
        avatar=agent.avatar,
        model=model_spec,
        provider_config_id=agent.provider_config_id,
        tools=agent.tools or [],
        knowledge=knowledge_sources,
        policies=agent.policies or {},
        is_default=agent.is_default,
        visibility=visibility,
        shared_group_ids=shared_group_ids or [],
        shared_user_ids=shared_user_ids or [],
        skill_ids=skill_ids or [],
        kind=cast(AgentKind, agent.kind if agent.kind == SUBAGENT_KIND else "agent"),
        subagent_ids=subagent_ids or [],
        subagent_settings=subagent_settings_of(agent) if agent.kind == SUBAGENT_KIND else None,
        run_limits=AgentRunLimits.model_validate(agent.run_limits or {}),
        has_api_key=bool(agent.api_key_encrypted),
        active_version_id=version_state.active_version_id if version_state else None,
        active_version_number=version_state.active_version_number if version_state else None,
        has_unpublished_changes=(version_state.has_unpublished_changes if version_state else False),
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


@router.get("", response_model=list[AgentResponse], status_code=status.HTTP_200_OK)
def list_agents(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
    kind: Annotated[AgentKind, Query(description="Chat agents or sub-agents")] = "agent",
) -> list[AgentResponse]:
    """Retrieves accessible agents of one kind in the active workspace.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        kind (AgentKind): ``agent`` (default) for chat agents, ``subagent`` for sub-agents.

    Returns:
        list[AgentResponse]: Agents the caller may see, by visibility, users and groups.
    """
    records = (
        db.query(Agent)
        .filter(Agent.workspace_id == ctx.workspace_id, Agent.kind == kind)
        .order_by(Agent.is_default.desc(), Agent.created_at.asc())
        .all()
    )
    agent_ids = [r.id for r in records]
    user_groups = _user_group_ids(db, ctx.workspace_id, ctx.user_id)
    groups_map = _agent_group_ids_map(db, agent_ids)
    users_map = _agent_user_ids_map(db, agent_ids)
    visible = [
        r
        for r in records
        if _can_access_agent(
            r,
            ctx,
            user_groups,
            set(groups_map.get(r.id, [])),
            set(users_map.get(r.id, [])),
        )
    ]
    creators_map = _creator_info_map(db, [r.created_by for r in visible])
    skills_map = _agent_skill_ids_map(db, [r.id for r in visible])
    subagents_map = subagent_ids_map(db, [r.id for r in visible])
    states = version_states(db, visible, skills_map, subagents_map)
    return [
        _to_response(
            r,
            groups_map.get(r.id, []),
            users_map.get(r.id, []),
            creators_map.get(r.created_by) if r.created_by else None,
            skills_map.get(r.id, []),
            subagents_map.get(r.id, []),
            states.get(r.id),
        )
        for r in visible
    ]


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: AgentCreate,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> AgentResponse:
    """Creates a new custom Enterprise AI Agent configuration inside the active workspace."""
    is_subagent = payload.kind == SUBAGENT_KIND
    if is_subagent:
        _require_subagent_description(payload.description)
        _ensure_unique_subagent_name(db, ctx.workspace_id, payload.name)
        # [Sub-agents] Never chatted with directly: no default flag, usable by any member
        payload.is_default = False
        payload.visibility = "workspace_public"
        payload.shared_group_ids = []
        payload.shared_user_ids = []
    # [Mutual Exclusivity] Unmark previous default within this workspace only
    if payload.is_default:
        (
            db.query(Agent)
            .filter(Agent.workspace_id == ctx.workspace_id, Agent.is_default == True)  # noqa: E712
            .update({"is_default": False})
        )

    encrypted_key = (
        encrypt_api_key(payload.model.api_key.strip())
        if payload.model.api_key and payload.model.api_key.strip()
        else None
    )

    # [Serialization] Convert knowledge source models to raw JSON dictionaries for storage
    serialized_knowledge = [
        k.model_dump() if hasattr(k, "model_dump") else k for k in payload.knowledge
    ]

    record = Agent(
        workspace_id=ctx.workspace_id,
        created_by=ctx.user_id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        avatar=payload.avatar or "Bot",
        instructions=payload.instructions.strip(),
        provider_id=payload.model.provider_id.strip().lower(),
        provider_config_id=payload.provider_config_id,
        model_name=payload.model.model_name.strip(),
        temperature=payload.model.temperature,
        max_tokens=payload.model.max_tokens,
        enable_reasoning=payload.model.enable_reasoning,
        reasoning_effort=payload.model.reasoning_effort,
        api_key_encrypted=encrypted_key,
        base_url=payload.model.base_url.strip() if payload.model.base_url else None,
        is_default=payload.is_default,
        visibility=payload.visibility,
        tools=payload.tools,
        knowledge=serialized_knowledge,
        policies=payload.policies,
        kind=payload.kind,
        subagent_settings=(
            (payload.subagent_settings or SubagentSettings()).model_dump() if is_subagent else {}
        ),
        run_limits=(
            payload.run_limits.model_dump() if payload.run_limits and not is_subagent else {}
        ),
    )
    db.add(record)
    db.flush()
    is_shared = payload.visibility in {"groups", "shared"}
    shared_ids = (
        _sync_agent_groups(db, record.id, ctx.workspace_id, payload.shared_group_ids)
        if is_shared
        else []
    )
    shared_uids = (
        _sync_agent_users(db, record.id, ctx.workspace_id, payload.shared_user_ids)
        if is_shared
        else []
    )
    skill_ids = sync_agent_skills(db, record.id, ctx.workspace_id, payload.skill_ids)
    subagent_ids = sync_agent_subagents(db, record, ctx.workspace_id, payload.subagent_ids)
    record_audit_event(
        db=db,
        action="agent.create",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="agent",
        resource_id=record.id,
        metadata={"name": record.name, "visibility": payload.visibility, "kind": payload.kind},
    )
    db.commit()
    db.refresh(record)

    creators_map = _creator_info_map(db, [record.created_by])
    return _to_response(
        record,
        shared_ids,
        shared_uids,
        creators_map.get(record.created_by) if record.created_by else None,
        skill_ids,
        subagent_ids,
        _version_state(db, record, skill_ids, subagent_ids),
    )


@router.get("/{agent_id}", response_model=AgentResponse, status_code=status.HTTP_200_OK)
def get_agent(
    agent_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> AgentResponse:
    """Retrieves an existing agent configuration by UUID if accessible to the caller."""
    record = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == ctx.workspace_id).first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{agent_id}' not found",
        )
    shared_ids = _agent_group_ids_map(db, [record.id]).get(record.id, [])
    shared_uids = _agent_user_ids_map(db, [record.id]).get(record.id, [])
    user_groups = _user_group_ids(db, ctx.workspace_id, ctx.user_id)
    if not _can_access_agent(record, ctx, user_groups, set(shared_ids), set(shared_uids)):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{agent_id}' not found",
        )
    creators_map = _creator_info_map(db, [record.created_by])
    record_skills = _agent_skill_ids_map(db, [record.id]).get(record.id, [])
    record_subagents = subagent_ids_map(db, [record.id]).get(record.id, [])
    return _to_response(
        record,
        shared_ids,
        shared_uids,
        creators_map.get(record.created_by) if record.created_by else None,
        record_skills,
        record_subagents,
        _version_state(db, record, record_skills, record_subagents),
    )


@router.put("/{agent_id}", response_model=AgentResponse, status_code=status.HTTP_200_OK)
def update_agent(
    agent_id: str,
    payload: AgentUpdate,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> AgentResponse:
    """Updates an existing agent configuration within the active workspace."""
    record = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == ctx.workspace_id).first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{agent_id}' not found",
        )
    if not can_modify_agent(record, ctx):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace admins or the agent creator can modify this agent.",
        )

    if record.kind == SUBAGENT_KIND:
        if payload.description is not None:
            _require_subagent_description(payload.description)
        if payload.name is not None:
            _ensure_unique_subagent_name(db, ctx.workspace_id, payload.name, record.id)
        # [Sub-agents] Kind is fixed at creation; chat-only settings never apply
        payload.is_default = None
        payload.visibility = None
        payload.shared_group_ids = None
        payload.shared_user_ids = None
        payload.subagent_ids = None
        if payload.subagent_settings is not None:
            record.subagent_settings = payload.subagent_settings.model_dump()

    if payload.is_default is True:
        (
            db.query(Agent)
            .filter(Agent.workspace_id == ctx.workspace_id, Agent.is_default == True)  # noqa: E712
            .update({"is_default": False})
        )
        record.is_default = True
    elif payload.is_default is False:
        record.is_default = False

    if payload.name is not None:
        record.name = payload.name.strip()
    if payload.description is not None:
        record.description = payload.description.strip() or None
    if payload.instructions is not None:
        record.instructions = payload.instructions.strip()
    if payload.avatar is not None:
        record.avatar = payload.avatar.strip() or "Bot"

    # [Model Attributes] Apply nested model configuration updates if provided
    if payload.model is not None:
        if payload.model.provider_id:
            record.provider_id = payload.model.provider_id.strip().lower()
        if payload.model.model_name:
            record.model_name = payload.model.model_name.strip()
        record.temperature = payload.model.temperature
        record.max_tokens = payload.model.max_tokens
        record.enable_reasoning = payload.model.enable_reasoning
        record.reasoning_effort = payload.model.reasoning_effort
        if payload.model.base_url is not None:
            record.base_url = payload.model.base_url.strip() or None
        if payload.model.api_key is not None:
            if payload.model.api_key.strip():
                record.api_key_encrypted = encrypt_api_key(payload.model.api_key.strip())
            else:
                record.api_key_encrypted = None

    if payload.tools is not None:
        record.tools = payload.tools
    if payload.knowledge is not None:
        record.knowledge = [k.model_dump() for k in payload.knowledge]
    if payload.policies is not None:
        record.policies = payload.policies
    if payload.provider_config_id is not None:
        record.provider_config_id = payload.provider_config_id or None
    if payload.visibility is not None:
        record.visibility = payload.visibility

    is_shared = record.visibility in {"groups", "shared"}
    if payload.shared_group_ids is not None or payload.visibility is not None:
        target_ids = (
            payload.shared_group_ids
            if payload.shared_group_ids is not None
            else _agent_group_ids_map(db, [record.id]).get(record.id, [])
        )
        shared_ids = _sync_agent_groups(
            db, record.id, ctx.workspace_id, target_ids if is_shared else []
        )
    else:
        shared_ids = _agent_group_ids_map(db, [record.id]).get(record.id, [])

    if payload.shared_user_ids is not None or payload.visibility is not None:
        target_uids = (
            payload.shared_user_ids
            if payload.shared_user_ids is not None
            else _agent_user_ids_map(db, [record.id]).get(record.id, [])
        )
        shared_uids = _sync_agent_users(
            db, record.id, ctx.workspace_id, target_uids if is_shared else []
        )
    else:
        shared_uids = _agent_user_ids_map(db, [record.id]).get(record.id, [])

    if payload.skill_ids is not None:
        sync_agent_skills(db, record.id, ctx.workspace_id, payload.skill_ids)
    if payload.subagent_ids is not None:
        sync_agent_subagents(db, record, ctx.workspace_id, payload.subagent_ids)
    if payload.run_limits is not None and record.kind != SUBAGENT_KIND:
        record.run_limits = payload.run_limits.model_dump()

    # [Audit] Field names only: instructions or keys could hold sensitive text
    changed = sorted(f for f in payload.model_fields_set if getattr(payload, f) is not None)
    sharing = {"visibility", "shared_group_ids", "shared_user_ids"} & set(changed)
    record_audit_event(
        db=db,
        action="agent.share_update" if sharing and set(changed) <= sharing else "agent.update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="agent",
        resource_id=record.id,
        metadata={
            "name": record.name,
            "fields": changed,
            **(
                {
                    "visibility": record.visibility,
                    "groups": len(shared_ids),
                    "people": len(shared_uids),
                }
                if sharing
                else {}
            ),
        },
    )
    db.commit()
    db.refresh(record)

    creators_map = _creator_info_map(db, [record.created_by])
    record_skills = _agent_skill_ids_map(db, [record.id]).get(record.id, [])
    record_subagents = subagent_ids_map(db, [record.id]).get(record.id, [])
    return _to_response(
        record,
        shared_ids,
        shared_uids,
        creators_map.get(record.created_by) if record.created_by else None,
        record_skills,
        record_subagents,
        _version_state(db, record, record_skills, record_subagents),
    )


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(
    agent_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_DELETE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Deletes an agent permanently from the active workspace, with its knowledge base files.

    Args:
        agent_id (str): Agent UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Raises:
        HTTPException: 404 when the agent is not in the workspace, 403 without the right to
            delete it.
    """
    record = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == ctx.workspace_id).first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{agent_id}' not found",
        )
    if not can_modify_agent(record, ctx):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only workspace admins or the agent creator can delete this agent.",
        )
    record_audit_event(
        db=db,
        action="agent.delete",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="agent",
        resource_id=record.id,
        metadata={"name": record.name},
    )
    knowledge_base = db.query(KnowledgeBase).filter(KnowledgeBase.agent_id == record.id).first()
    if knowledge_base is not None:
        # [Cleanup] Row cascades miss stored files, spreadsheet tables and cached descriptions
        purge_knowledge_base(db, knowledge_base)
    db.delete(record)
    db.commit()
