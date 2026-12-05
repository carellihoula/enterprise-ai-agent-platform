"""API endpoints managing the skills library of a workspace.

Every member who can read agents can list skills; creating requires the right to write agents,
and changing or deleting a skill is reserved to its creator and workspace admins, like agents.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.core.rate_limit import get_rate_limit_key, limiter
from app.models.skill_schemas import (
    SkillCreate,
    SkillParseRequest,
    SkillParseResponse,
    SkillResourceInput,
    SkillResponse,
    SkillUpdate,
)
from app.models.skills import AgentSkill, Skill, SkillResource
from app.services.skills import SkillParseError, parse_skill_markdown

router = APIRouter(prefix="/skills", tags=["Skills"])

_MAX_IMPORT_BYTES = 200_000


def _can_edit(skill: Skill, ctx: AuthContext) -> bool:
    """Tells whether the caller may change or delete a skill.

    Args:
        skill (Skill): Skill.
        ctx (AuthContext): Caller context.

    Returns:
        bool: True for workspace owners and admins, and for the skill's creator.
    """
    return ctx.role in {"owner", "admin"} or skill.created_by == ctx.user_id


def _agent_counts(db: Session, skill_ids: list[str]) -> dict[str, int]:
    """Counts the agents using each skill.

    Args:
        db (Session): Database session.
        skill_ids (list[str]): Skill UUIDs.

    Returns:
        dict[str, int]: Agent count by skill id.
    """
    if not skill_ids:
        return {}
    rows = (
        db.query(AgentSkill.skill_id, func.count(AgentSkill.id))
        .filter(AgentSkill.skill_id.in_(skill_ids))
        .group_by(AgentSkill.skill_id)
        .all()
    )
    return {str(skill_id): int(count) for skill_id, count in rows}


def _to_response(skill: Skill, ctx: AuthContext, agent_count: int) -> SkillResponse:
    """Serializes a skill for the caller.

    Args:
        skill (Skill): Skill with its resources loaded.
        ctx (AuthContext): Caller context.
        agent_count (int): Number of agents using it.

    Returns:
        SkillResponse: Public representation.
    """
    response = SkillResponse.model_validate(skill)
    response.agent_count = agent_count
    response.can_edit = _can_edit(skill, ctx)
    return response


def _load_skill(db: Session, ctx: AuthContext, skill_id: str) -> Skill:
    """Loads a skill of the caller's workspace.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        skill_id (str): Skill UUID.

    Returns:
        Skill: The skill with its resources.

    Raises:
        DomainError: 404 when the skill is not in the workspace.
    """
    skill = (
        db.query(Skill)
        .options(selectinload(Skill.resources))
        .filter(Skill.id == skill_id, Skill.workspace_id == ctx.workspace_id)
        .first()
    )
    if skill is None:
        raise DomainError("Skill not found.", "NOT_FOUND", 404)
    return skill


def _ensure_unique_name(db: Session, ctx: AuthContext, name: str, skill_id: str | None) -> None:
    """Rejects a name already used by another skill of the workspace.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        name (str): Wanted name.
        skill_id (str | None): Skill being renamed, excluded from the check.

    Raises:
        DomainError: 409 when the name is taken.
    """
    query = db.query(Skill.id).filter(Skill.workspace_id == ctx.workspace_id, Skill.name == name)
    if skill_id:
        query = query.filter(Skill.id != skill_id)
    if query.first():
        raise DomainError(f"A skill named '{name}' already exists.", "CONFLICT", 409)


def _replace_resources(skill: Skill, resources: list[SkillResourceInput]) -> None:
    """Replaces the files of a skill.

    Args:
        skill (Skill): Skill to update.
        resources (list[SkillResourceInput]): New full list of files.

    Raises:
        DomainError: 422 when two files share a name.
    """
    names = [resource.filename.strip() for resource in resources]
    if len(names) != len(set(names)):
        raise DomainError("Two files of the skill have the same name.", "VALIDATION_ERROR", 422)
    skill.resources = [
        SkillResource(filename=resource.filename.strip(), content=resource.content)
        for resource in resources
    ]


def _create(db: Session, ctx: AuthContext, payload: SkillCreate, action: str) -> SkillResponse:
    """Creates a skill and records the audit event.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        payload (SkillCreate): Skill fields.
        action (str): Audit action name.

    Returns:
        SkillResponse: The created skill.
    """
    _ensure_unique_name(db, ctx, payload.name, None)
    skill = Skill(
        workspace_id=ctx.workspace_id,
        name=payload.name,
        description=payload.description.strip(),
        instructions=payload.instructions.strip(),
        created_by=ctx.user_id,
    )
    _replace_resources(skill, payload.resources)
    db.add(skill)
    db.flush()
    record_audit_event(
        db,
        action,
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="skill",
        resource_id=skill.id,
        metadata={"name": skill.name},
    )
    db.commit()
    return _to_response(_load_skill(db, ctx, skill.id), ctx, 0)


@router.get("", response_model=list[SkillResponse], summary="List the workspace skills")
def list_skills(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> list[SkillResponse]:
    """Lists the skills of the active workspace.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        list[SkillResponse]: Skills sorted by name.
    """
    skills = (
        db.query(Skill)
        .options(selectinload(Skill.resources))
        .filter(Skill.workspace_id == ctx.workspace_id)
        .order_by(Skill.name)
        .all()
    )
    counts = _agent_counts(db, [skill.id for skill in skills])
    return [_to_response(skill, ctx, counts.get(skill.id, 0)) for skill in skills]


@router.post(
    "", response_model=SkillResponse, status_code=status.HTTP_201_CREATED, summary="Create a skill"
)
def create_skill(
    payload: SkillCreate,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> SkillResponse:
    """Creates a skill in the active workspace.

    Args:
        payload (SkillCreate): Skill fields.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        SkillResponse: The created skill.
    """
    return _create(db, ctx, payload, "skill.created")


@router.post("/parse", response_model=SkillParseResponse, summary="Split a pasted SKILL.md text")
def parse_skill(
    payload: SkillParseRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
) -> SkillParseResponse:
    """Reads name, description and instructions from a pasted SKILL.md, without saving.

    The form calls it when the instructions field starts with a frontmatter, so pasting a
    whole file fills the name and description fields with the same strict rules as an import.

    Args:
        payload (SkillParseRequest): Pasted text.
        ctx (AuthContext): Caller context.

    Returns:
        SkillParseResponse: The three fields.

    Raises:
        DomainError: 422 with the reason when the text does not follow the format.
    """
    try:
        parsed = parse_skill_markdown(payload.content)
    except SkillParseError as exc:
        raise DomainError(str(exc), "VALIDATION_ERROR", 422) from exc
    return SkillParseResponse(
        name=parsed.name, description=parsed.description, instructions=parsed.instructions
    )


@router.post(
    "/import",
    response_model=SkillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Import a SKILL.md file",
)
@limiter.limit("20/minute", key_func=get_rate_limit_key)
async def import_skill(
    request: Request,
    response: Response,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
) -> SkillResponse:
    """Creates a skill from a SKILL.md file, refusing files that do not follow the format.

    The file must start with a frontmatter holding a valid ``name`` and a ``description``,
    followed by the instructions; nothing is guessed from the file name.

    Args:
        request (Request): Incoming request, used by the rate limiter.
        response (Response): Outgoing response, receiving the rate limit headers.
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        file (UploadFile): SKILL.md file.

    Returns:
        SkillResponse: The created skill.

    Raises:
        DomainError: 413 for a too large file, 422 for an unreadable or incomplete one.
    """
    raw = await file.read(_MAX_IMPORT_BYTES + 1)
    if len(raw) > _MAX_IMPORT_BYTES:
        raise DomainError("The skill file exceeds 200 KB.", "FILE_TOO_LARGE", 413)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DomainError("The skill file must be UTF-8 text.", "VALIDATION_ERROR", 422) from exc
    try:
        parsed = parse_skill_markdown(text)
    except SkillParseError as exc:
        raise DomainError(str(exc), "VALIDATION_ERROR", 422) from exc
    payload = SkillCreate(
        name=parsed.name, description=parsed.description, instructions=parsed.instructions
    )
    return _create(db, ctx, payload, "skill.imported")


@router.get("/{skill_id}", response_model=SkillResponse, summary="Get a skill")
def get_skill(
    skill_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> SkillResponse:
    """Returns one skill of the active workspace.

    Args:
        skill_id (str): Skill UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        SkillResponse: The skill.
    """
    skill = _load_skill(db, ctx, skill_id)
    return _to_response(skill, ctx, _agent_counts(db, [skill.id]).get(skill.id, 0))


@router.put("/{skill_id}", response_model=SkillResponse, summary="Update a skill")
def update_skill(
    skill_id: str,
    payload: SkillUpdate,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> SkillResponse:
    """Changes a skill; agents using it get the new version on their next message.

    Args:
        skill_id (str): Skill UUID.
        payload (SkillUpdate): Fields to change.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        SkillResponse: The updated skill.

    Raises:
        DomainError: 403 when the caller may not edit the skill.
    """
    skill = _load_skill(db, ctx, skill_id)
    if not _can_edit(skill, ctx):
        raise DomainError(
            "Only workspace admins or the skill creator can change it.", "FORBIDDEN", 403
        )
    if payload.name is not None and payload.name != skill.name:
        _ensure_unique_name(db, ctx, payload.name, skill.id)
        skill.name = payload.name
    if payload.description is not None:
        skill.description = payload.description.strip()
    if payload.instructions is not None:
        skill.instructions = payload.instructions.strip()
    if payload.resources is not None:
        _replace_resources(skill, payload.resources)
    record_audit_event(
        db,
        "skill.updated",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="skill",
        resource_id=skill.id,
        metadata={"name": skill.name},
    )
    db.commit()
    skill = _load_skill(db, ctx, skill_id)
    return _to_response(skill, ctx, _agent_counts(db, [skill.id]).get(skill.id, 0))


@router.delete("/{skill_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a skill")
def delete_skill(
    skill_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Deletes a skill; it is detached from every agent that used it.

    Args:
        skill_id (str): Skill UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        Response: Empty 204 response.

    Raises:
        DomainError: 403 when the caller may not delete the skill.
    """
    skill = _load_skill(db, ctx, skill_id)
    if not _can_edit(skill, ctx):
        raise DomainError(
            "Only workspace admins or the skill creator can delete it.", "FORBIDDEN", 403
        )
    record_audit_event(
        db,
        "skill.deleted",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="skill",
        resource_id=skill.id,
        metadata={"name": skill.name},
    )
    # [Detach] Links are removed explicitly so SQLite tests behave like Postgres cascades
    db.query(AgentSkill).filter(AgentSkill.skill_id == skill.id).delete(synchronize_session=False)
    db.delete(skill)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
