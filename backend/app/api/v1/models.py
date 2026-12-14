"""API endpoints for managing workspace-level LLM provider configurations and model catalogs."""

from __future__ import annotations

import json
import time
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.core.security import decrypt_api_key, encrypt_api_key, mask_api_key
from app.models.entities import WorkspaceProviderConfig
from app.models.knowledge import KnowledgeBase
from app.providers.llm.base import ChatMessage, MessageRole, ModelConfig
from app.providers.llm.langchain_provider import ProviderAdapterRegistry
from app.services.knowledge.credentials import KnowledgeConfigError
from app.services.knowledge.embeddings import (
    build_embedding_target,
    embedding_family,
    measure_dimension,
)
from app.services.observability import (
    TelemetryContext,
    provider_display_name,
    set_telemetry_context,
)

router = APIRouter(prefix="/models", tags=["Models"])


class ProviderConfigUpsertRequest(BaseModel):
    """Payload to create or update a provider's model catalog and encrypted credentials."""

    custom_name: str | None = Field(default=None, max_length=100)
    models: list[str] = Field(default_factory=list)
    base_url: str | None = Field(default=None, max_length=255)
    api_key: str | None = Field(
        default=None,
        description="Plaintext API key (encrypted at rest); omit to keep existing, empty string to clear.",
    )
    custom_headers: dict[str, str] | None = Field(
        default=None,
        description="Optional HTTP headers for enterprise AI gateways (encrypted at rest); omit to keep existing.",
    )
    embedding_models: list[str] | None = Field(
        default=None,
        description="Embedding model names; new ones are tested on save. Omit to keep existing.",
    )


class EmbeddingModelEntry(BaseModel):
    """An embedding model declared in a provider configuration.

    Attributes:
        name (str): Model identifier at the provider.
        dimension (int): Vector size measured when the model was added.
    """

    name: str
    dimension: int


class ProviderConfigResponse(BaseModel):
    """Public response for a workspace provider configuration with masked credentials."""

    id: str
    provider_id: str
    custom_name: str | None = None
    models: list[str] = Field(default_factory=list)
    embedding_models: list[EmbeddingModelEntry] = Field(default_factory=list)
    base_url: str | None = None
    has_api_key: bool
    masked_api_key: str | None = None
    custom_header_keys: list[str] = Field(default_factory=list)
    updated_at: datetime


class ProviderTestRequest(BaseModel):
    """Payload to test live connectivity to a configured or unsaved LLM provider."""

    provider_id: str = Field(..., min_length=1)
    config_id: str | None = Field(default=None)
    model_name: str = Field(..., min_length=1)
    base_url: str | None = Field(default=None, max_length=255)
    api_key: str | None = Field(default=None)
    custom_headers: dict[str, str] | None = Field(default=None)


class ProviderTestResponse(BaseModel):
    """Connectivity test outcome returned to the Models UI."""

    ok: bool
    latency_ms: int
    message: str


def _decrypt_headers(cipher: str | None) -> dict[str, str]:
    """Decrypts stored custom HTTP headers JSON or returns an empty dictionary."""
    if not cipher:
        return {}
    raw = decrypt_api_key(cipher)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if str(k).strip()}
    except ValueError:
        return {}
    return {}


def _to_response(cfg: WorkspaceProviderConfig) -> ProviderConfigResponse:
    """Converts a WorkspaceProviderConfig ORM entity into a masked public response."""
    plain_key = decrypt_api_key(cfg.api_key_encrypted) if cfg.api_key_encrypted else None
    headers = _decrypt_headers(cfg.custom_headers_encrypted)
    return ProviderConfigResponse(
        id=cfg.id,
        provider_id=cfg.provider_id,
        custom_name=cfg.custom_name,
        models=list(cfg.models or []),
        embedding_models=[
            EmbeddingModelEntry(name=str(item["name"]), dimension=int(item["dimension"]))
            for item in cfg.embedding_models or []
        ],
        base_url=cfg.base_url,
        has_api_key=bool(cfg.api_key_encrypted),
        masked_api_key=mask_api_key(plain_key),
        custom_header_keys=list(headers.keys()),
        updated_at=cfg.updated_at,
    )


def _apply_payload(
    record: WorkspaceProviderConfig,
    payload: ProviderConfigUpsertRequest,
    user_id: str,
) -> list[str]:
    """Applies model list, endpoint, and encrypted API key/header updates onto a config entity."""
    clean_models = list(dict.fromkeys(m.strip() for m in payload.models if m.strip()))
    if not clean_models and not any(name.strip() for name in payload.embedding_models or []):
        raise DomainError("At least one model is required.", status_code=400)

    record.custom_name = payload.custom_name.strip() if payload.custom_name else None
    record.models = clean_models
    record.base_url = payload.base_url.strip() if payload.base_url else None
    record.updated_by = user_id

    if payload.api_key is not None:
        stripped_key = payload.api_key.strip()
        if stripped_key:
            # [Security] Encrypt the API key at rest using Fernet AES-128-CBC + HMAC
            record.api_key_encrypted = encrypt_api_key(stripped_key)
        else:
            record.api_key_encrypted = None

    if payload.custom_headers is not None:
        clean_headers = {
            k.strip(): v.strip()
            for k, v in payload.custom_headers.items()
            if k.strip() and v.strip()
        }
        record.custom_headers_encrypted = (
            encrypt_api_key(json.dumps(clean_headers)) if clean_headers else None
        )

    if record.provider_id != "custom" and not record.api_key_encrypted:
        raise DomainError(
            f"An API key is required for provider '{record.provider_id}'.",
            status_code=400,
        )
    return clean_models


# [Disambiguation] Built-in adapter ids cannot name a custom provider, or usage and prices
# would mix a custom endpoint with the real provider
_RESERVED_PROVIDER_NAMES = frozenset(
    {
        "openai",
        "anthropic",
        "claude",
        "gemini",
        "google",
        "mistral",
        "mistralai",
        "groq",
        "openrouter",
        "custom",
    }
)


def _ensure_name_not_reserved(name: str) -> None:
    """Rejects custom provider names that collide with built-in provider identifiers.

    Args:
        name (str): Trimmed custom provider name.

    Raises:
        DomainError: If the name matches a built-in provider identifier (case-insensitive).
    """
    if name.lower() in _RESERVED_PROVIDER_NAMES:
        raise DomainError(
            f"'{name}' is reserved for a built-in provider. Choose another name.",
            status_code=400,
        )


@router.get("", response_model=list[ProviderConfigResponse], status_code=status.HTTP_200_OK)
def list_provider_configs(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> list[ProviderConfigResponse]:
    """Lists all configured LLM providers and their model catalogs for the active workspace."""
    rows = (
        db.query(WorkspaceProviderConfig)
        .filter(WorkspaceProviderConfig.workspace_id == ctx.workspace_id)
        .order_by(
            WorkspaceProviderConfig.provider_id.asc(), WorkspaceProviderConfig.created_at.asc()
        )
        .all()
    )
    return [_to_response(r) for r in rows]


@router.post("/test", response_model=ProviderTestResponse, status_code=status.HTTP_200_OK)
async def test_provider_connection(
    payload: ProviderTestRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MODELS_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ProviderTestResponse:
    """Tests live connectivity to an LLM provider or enterprise gateway with a minimal 1-token call."""
    stored: WorkspaceProviderConfig | None = None
    if payload.config_id:
        stored = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.id == payload.config_id,
                WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
            )
            .first()
        )
    elif payload.provider_id.strip().lower() != "custom":
        stored = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
                WorkspaceProviderConfig.provider_id == payload.provider_id.strip().lower(),
            )
            .first()
        )

    resolved_key = payload.api_key.strip() if payload.api_key and payload.api_key.strip() else None
    if not resolved_key and stored and stored.api_key_encrypted:
        resolved_key = decrypt_api_key(stored.api_key_encrypted)

    resolved_base_url = (
        payload.base_url.strip() if payload.base_url and payload.base_url.strip() else None
    )
    if not resolved_base_url and stored and stored.base_url:
        resolved_base_url = stored.base_url

    resolved_headers = (
        {k.strip(): v.strip() for k, v in payload.custom_headers.items() if k.strip() and v.strip()}
        if payload.custom_headers is not None
        else (_decrypt_headers(stored.custom_headers_encrypted) if stored else {})
    )

    provider_params = {"default_headers": resolved_headers} if resolved_headers else {}
    # [Usage Attribution] Connection tests are real billed calls; record them under their own
    # kind so they appear in workspace usage without inflating chat figures
    set_telemetry_context(
        TelemetryContext(
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            kind="connection_test",
            provider_config_id=stored.id if stored else None,
            provider_name=provider_display_name(stored) if stored else payload.provider_id,
        )
    )
    started = time.perf_counter()
    try:
        provider = ProviderAdapterRegistry.get_provider(
            ModelConfig(
                provider_id=payload.provider_id.strip().lower(),
                model_name=payload.model_name.strip(),
                temperature=0.0,
                max_tokens=8,
                base_url=resolved_base_url,
                api_key=resolved_key,
                provider_params=provider_params,
            )
        )
        await provider.generate([ChatMessage(role=MessageRole.USER, content="Reply with OK.")])
        latency_ms = int((time.perf_counter() - started) * 1000)
        return ProviderTestResponse(
            ok=True,
            latency_ms=latency_ms,
            message=f"Connected to {payload.model_name.strip()} in {latency_ms} ms.",
        )
    except Exception as exc:
        latency_ms = int((time.perf_counter() - started) * 1000)
        return ProviderTestResponse(
            ok=False,
            latency_ms=latency_ms,
            message=str(exc) or "Connection failed.",
        )


@router.post("/custom", response_model=ProviderConfigResponse, status_code=status.HTTP_201_CREATED)
def create_custom_provider_config(
    payload: ProviderConfigUpsertRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MODELS_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ProviderConfigResponse:
    """Creates a new named custom OpenAI-compatible provider configuration in the workspace."""
    clean_name = (payload.custom_name or "").strip()
    if not clean_name:
        raise DomainError("Custom provider name is required.", status_code=400)
    _ensure_name_not_reserved(clean_name)

    dup = (
        db.query(WorkspaceProviderConfig)
        .filter(
            WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
            WorkspaceProviderConfig.provider_id == "custom",
            func.lower(WorkspaceProviderConfig.custom_name) == clean_name.lower(),
        )
        .first()
    )
    if dup:
        raise DomainError(f"Custom provider '{clean_name}' already exists.", status_code=409)

    record = WorkspaceProviderConfig(workspace_id=ctx.workspace_id, provider_id="custom")
    db.add(record)
    clean_models = _apply_payload(record, payload, ctx.user_id)
    db.flush()
    _sync_embedding_models(db, record, payload.embedding_models)
    record_audit_event(
        db=db,
        action="models.custom_provider_create",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="provider_config",
        resource_id=record.id,
        metadata={"custom_name": clean_name, "model_count": len(clean_models)},
    )
    db.commit()
    db.refresh(record)
    return _to_response(record)


@router.put(
    "/id/{config_id}", response_model=ProviderConfigResponse, status_code=status.HTTP_200_OK
)
def update_provider_config_by_id(
    config_id: str,
    payload: ProviderConfigUpsertRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MODELS_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ProviderConfigResponse:
    """Updates a specific workspace provider configuration by UUID."""
    record = (
        db.query(WorkspaceProviderConfig)
        .filter(
            WorkspaceProviderConfig.id == config_id,
            WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
        )
        .first()
    )
    if not record:
        raise DomainError("Provider configuration not found.", status_code=404)

    if record.provider_id == "custom":
        clean_name = (payload.custom_name or "").strip()
        if not clean_name:
            raise DomainError("Custom provider name is required.", status_code=400)
        _ensure_name_not_reserved(clean_name)
        dup = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
                WorkspaceProviderConfig.provider_id == "custom",
                func.lower(WorkspaceProviderConfig.custom_name) == clean_name.lower(),
                WorkspaceProviderConfig.id != config_id,
            )
            .first()
        )
        if dup:
            raise DomainError(f"Custom provider '{clean_name}' already exists.", status_code=409)

    clean_models = _apply_payload(record, payload, ctx.user_id)
    db.flush()
    _sync_embedding_models(db, record, payload.embedding_models)
    record_audit_event(
        db=db,
        action="models.provider_config_update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="provider_config",
        resource_id=record.id,
        metadata={"provider_id": record.provider_id, "model_count": len(clean_models)},
    )
    db.commit()
    db.refresh(record)
    return _to_response(record)


@router.delete("/id/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_provider_config_by_id(
    config_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MODELS_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Deletes a provider configuration from the active workspace."""
    record = (
        db.query(WorkspaceProviderConfig)
        .filter(
            WorkspaceProviderConfig.id == config_id,
            WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
        )
        .first()
    )
    if not record:
        raise DomainError("Provider configuration not found.", status_code=404)
    if _knowledge_users(db, record.id):
        raise DomainError(
            "Agents index their files with an embedding model of this provider; switch them to "
            "another model first.",
            error_code="CONFLICT",
            status_code=409,
        )
    db.delete(record)
    db.commit()


@router.put("/{provider_id}", response_model=ProviderConfigResponse, status_code=status.HTTP_200_OK)
def upsert_provider_config(
    provider_id: str,
    payload: ProviderConfigUpsertRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MODELS_MANAGE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ProviderConfigResponse:
    """Creates or updates a standard provider's model list and Fernet-encrypted API key."""
    clean_provider = provider_id.strip().lower()
    record = (
        db.query(WorkspaceProviderConfig)
        .filter(
            WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
            WorkspaceProviderConfig.provider_id == clean_provider,
        )
        .first()
    )
    if not record:
        record = WorkspaceProviderConfig(
            workspace_id=ctx.workspace_id,
            provider_id=clean_provider,
        )
        db.add(record)

    clean_models = _apply_payload(record, payload, ctx.user_id)
    db.flush()
    _sync_embedding_models(db, record, payload.embedding_models)
    record_audit_event(
        db=db,
        action="models.provider_config_update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="provider_config",
        resource_id=record.id,
        metadata={"provider_id": clean_provider, "model_count": len(clean_models)},
    )
    db.commit()
    db.refresh(record)
    return _to_response(record)


def _knowledge_users(db: Session, config_id: str, model: str | None = None) -> int:
    """Counts the knowledge bases indexed with an embedding model of a configuration.

    Args:
        db (Session): Database session.
        config_id (str): Configuration UUID.
        model (str | None): Embedding model name, or None for any model of the configuration.

    Returns:
        int: Number of knowledge bases.
    """
    query = db.query(KnowledgeBase.id).filter(
        KnowledgeBase.embedding_provider_config_id == config_id
    )
    if model is not None:
        query = query.filter(KnowledgeBase.embedding_model == model)
    return query.count()


def _sync_embedding_models(
    db: Session, record: WorkspaceProviderConfig, names: list[str] | None
) -> None:
    """Saves the embedding models of a provider together with the rest of its configuration.

    New models are checked with a real call using the key being saved, which also measures
    their vector size; models already listed keep their measured size. A model still used by
    an agent cannot be removed.

    Args:
        db (Session): Database session (the configuration is flushed, not committed).
        record (WorkspaceProviderConfig): Provider configuration being saved.
        names (list[str] | None): Requested embedding model names, or None to keep them as is.

    Raises:
        DomainError: If the provider has no embeddings, a used model is removed, or a new
            model fails its check.
    """
    if names is None:
        return
    requested = list(dict.fromkeys(name.strip() for name in names if name.strip()))
    existing = {str(item["name"]): item for item in record.embedding_models or []}
    for removed in set(existing) - set(requested):
        if _knowledge_users(db, record.id, removed):
            raise DomainError(
                f"Agents index their files with '{removed}'; switch them to another model first.",
                error_code="CONFLICT",
                status_code=409,
            )
    family = embedding_family(record.provider_id)
    if requested and family is None:
        raise DomainError(
            "This provider has no embedding models.", error_code="VALIDATION_ERROR", status_code=422
        )
    entries: list[dict[str, object]] = []
    for name in requested:
        if name in existing:
            entries.append(existing[name])
            continue
        try:
            target = build_embedding_target(
                db, record.workspace_id, str(family), name, 0, record.id, None, None
            )
            entries.append({"name": name, "dimension": measure_dimension(target)})
        except KnowledgeConfigError as exc:
            raise DomainError(
                f"Embedding model '{name}': {exc}", error_code="KNOWLEDGE_CONFIG", status_code=422
            ) from exc
    # [JSON Mutation] Assign a new list so SQLAlchemy detects the change
    record.embedding_models = entries
