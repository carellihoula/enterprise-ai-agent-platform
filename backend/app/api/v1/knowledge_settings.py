"""Workspace settings of the Knowledge (RAG) page: the vision model.

The vision model must read a test image before it is saved. Its key either comes from Models
(reused, never copied) or is stored encrypted for it only, and is never returned by the API.
Embedding models are configured per provider in Models.
"""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.core.security import encrypt_api_key
from app.models.entities import WorkspaceProviderConfig
from app.models.knowledge import KnowledgeVisionConfig
from app.models.knowledge_schemas import (
    ModelCredentialsInput,
    VisionConfigInput,
    VisionConfigResponse,
)
from app.services.knowledge.credentials import KnowledgeConfigError, normalize_provider_id
from app.services.knowledge.vision import build_vision_target, check_vision_model

router = APIRouter(prefix="/knowledge", tags=["Knowledge settings"])

_PROVIDER_NAMES: dict[str, str] = {
    "gemini": "Google Gemini",
    "google": "Google Gemini",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "mistral": "Mistral AI",
    "mistralai": "Mistral AI",
    "groq": "Groq",
    "openrouter": "OpenRouter",
}

ReadContext = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))]
WriteContext = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))]
DbSession = Annotated[Session, Depends(get_db)]


def _config_error(exc: KnowledgeConfigError) -> DomainError:
    """Converts a configuration error into a 422 response.

    Args:
        exc (KnowledgeConfigError): Error raised while resolving or checking a model.

    Returns:
        DomainError: Validation error carrying the message.
    """
    return DomainError(str(exc), error_code="KNOWLEDGE_CONFIG", status_code=422)


def _apply_credentials(
    db: Session,
    ctx: AuthContext,
    row: KnowledgeVisionConfig,
    provider_id: str,
    payload: ModelCredentialsInput,
    is_new: bool,
) -> None:
    """Stores how a model gets its key: a reused Models configuration or its own key.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        row (KnowledgeVisionConfig): Model being saved.
        provider_id (str): Canonical provider id of the model.
        payload (ModelCredentialsInput): Credential choice.
        is_new (bool): Whether the row is being created (an own key is then required to be
            sent explicitly, otherwise the stored one is kept).

    Raises:
        DomainError: If the chosen Models configuration is missing or for another provider.
    """
    if payload.credential_source == "models":
        config = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.id == payload.provider_config_id,
                WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
            )
            .first()
        )
        if config is None:
            raise DomainError("Choose a provider configured in Models.", "NOT_FOUND", 404)
        if normalize_provider_id(config.provider_id) != provider_id:
            raise DomainError(
                "The Models configuration is for another provider.", "VALIDATION_ERROR", 422
            )
        row.provider_config_id = config.id
        row.api_key_encrypted = None
        row.base_url = None
        return
    row.provider_config_id = None
    if payload.api_key:
        row.api_key_encrypted = encrypt_api_key(payload.api_key.strip())
    elif is_new:
        row.api_key_encrypted = None
    row.base_url = (payload.base_url or "").strip() or None


def _config_labels(db: Session, workspace_id: str) -> dict[str, str]:
    """Display names of the workspace provider configurations.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID.

    Returns:
        dict[str, str]: Label by configuration id.
    """
    rows = (
        db.query(WorkspaceProviderConfig)
        .filter(WorkspaceProviderConfig.workspace_id == workspace_id)
        .all()
    )
    return {
        row.id: row.custom_name or _PROVIDER_NAMES.get(row.provider_id, row.provider_id)
        for row in rows
    }


def _credentials_view(row: KnowledgeVisionConfig, labels: dict[str, str]) -> dict[str, object]:
    """Builds the public credentials summary of a model.

    Args:
        row (KnowledgeVisionConfig): Stored model.
        labels (dict[str, str]): Models configuration labels.

    Returns:
        dict[str, object]: Fields of ``ModelCredentialsView``.
    """
    return {
        "credential_source": "models" if row.provider_config_id else "own",
        "provider_config_id": row.provider_config_id,
        "provider_config_label": labels.get(row.provider_config_id or ""),
        "has_own_key": bool(row.api_key_encrypted),
        "base_url": row.base_url,
    }


def _vision_response(row: KnowledgeVisionConfig, db: Session) -> VisionConfigResponse:
    """Serializes the workspace vision model.

    Args:
        row (KnowledgeVisionConfig): Stored configuration.
        db (Session): Database session.

    Returns:
        VisionConfigResponse: Public representation.
    """
    return VisionConfigResponse(
        provider_id=row.provider_id,
        model=row.model,
        updated_at=row.updated_at,
        **_credentials_view(row, _config_labels(db, row.workspace_id)),  # type: ignore[arg-type]
    )


@router.get("/vision", response_model=VisionConfigResponse | None)
def get_vision_config(ctx: ReadContext, db: DbSession) -> VisionConfigResponse | None:
    """Returns the workspace vision model, or null when documents are indexed as text only.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VisionConfigResponse | None: The vision model, if any.
    """
    row = db.query(KnowledgeVisionConfig).filter_by(workspace_id=ctx.workspace_id).first()
    return _vision_response(row, db) if row else None


@router.put("/vision", response_model=VisionConfigResponse)
async def set_vision_config(
    payload: VisionConfigInput, ctx: WriteContext, db: DbSession
) -> VisionConfigResponse:
    """Sets the workspace vision model after checking that it reads a test image.

    Args:
        payload (VisionConfigInput): Model and credentials.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VisionConfigResponse: The saved configuration.

    Raises:
        DomainError: If the model cannot be reached or does not read images.
    """
    provider = normalize_provider_id(payload.provider_id)
    row = db.query(KnowledgeVisionConfig).filter_by(workspace_id=ctx.workspace_id).first()
    is_new = row is None
    if row is None:
        row = KnowledgeVisionConfig(workspace_id=ctx.workspace_id)
    if (
        not is_new
        and provider != row.provider_id
        and payload.credential_source == "own"
        and not payload.api_key
    ):
        # [Provider Switch] A key of the previous provider must not be sent to the new one
        row.api_key_encrypted = None
    row.provider_id = provider
    row.model = payload.model.strip()
    row.updated_by = ctx.user_id
    _apply_credentials(db, ctx, row, provider, payload, is_new=is_new)
    try:
        target = build_vision_target(
            db,
            ctx.workspace_id,
            row.provider_id,
            row.model,
            row.provider_config_id,
            row.api_key_encrypted,
            row.base_url,
        )
        await asyncio.to_thread(check_vision_model, target)
    except KnowledgeConfigError as exc:
        db.rollback()
        raise _config_error(exc) from exc
    if is_new:
        db.add(row)
    record_audit_event(
        db,
        "knowledge_vision.updated",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="knowledge_vision",
        metadata={"provider": provider, "model": row.model},
    )
    db.commit()
    db.refresh(row)
    return _vision_response(row, db)


@router.delete("/vision", status_code=status.HTTP_204_NO_CONTENT)
def clear_vision_config(ctx: WriteContext, db: DbSession) -> Response:
    """Turns vision off: documents are then indexed as text only.

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        Response: Empty 204 response.
    """
    db.query(KnowledgeVisionConfig).filter_by(workspace_id=ctx.workspace_id).delete()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
