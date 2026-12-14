"""API endpoints managing agent knowledge bases, their documents and test retrieval.

Every route resolves the knowledge base inside the caller's workspace first, then applies the
same rules as the parent agent: reading requires access to the agent, changing requires the
right to modify it.
"""

import asyncio
import hashlib
import logging
from collections import Counter
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.v1.agents import (
    _agent_group_ids_map,
    _agent_user_ids_map,
    _can_access_agent,
    _user_group_ids,
    can_modify_agent,
)
from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.core.rate_limit import get_rate_limit_key, limiter
from app.models.entities import Agent, WorkspaceProviderConfig
from app.models.knowledge import KnowledgeBase, KnowledgeDocument
from app.models.knowledge_schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
    KnowledgeDocumentResponse,
    KnowledgeSearchHit,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeUploadResponse,
    VisionCheckRequest,
    VisionCheckResponse,
)
from app.services.attachment_service import sanitize_filename
from app.services.knowledge.credentials import KnowledgeConfigError
from app.services.knowledge.embeddings import embedding_family
from app.services.knowledge.ingestion import (
    FILE_TYPE_BY_EXTENSION,
    MIME_BY_FILE_TYPE,
    clear_knowledge_base_index,
    purge_knowledge_base,
    remove_document_chunks,
    schedule_ingestion,
)
from app.services.knowledge.search import search_knowledge
from app.services.knowledge.vision import (
    check_vision_model,
    drop_unused_vision_cache,
    resolve_vision_choice,
)
from app.services.storage_service import get_storage_backend

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/knowledge-bases", tags=["Knowledge"])


def _not_found(what: str) -> DomainError:
    """Builds a 404 error.

    Args:
        what (str): Missing resource label.

    Returns:
        DomainError: Not-found error.
    """
    return DomainError(f"{what} not found.", error_code="NOT_FOUND", status_code=404)


def _load_agent(db: Session, ctx: AuthContext, agent_id: str, write: bool) -> Agent:
    """Loads an agent of the caller's workspace and checks read or write access.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        agent_id (str): Agent UUID.
        write (bool): Whether the caller must be allowed to modify the agent.

    Returns:
        Agent: The agent.

    Raises:
        DomainError: 404 when invisible to the caller, 403 when read-only.
    """
    agent = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == ctx.workspace_id).first()
    )
    if agent is None:
        raise _not_found("Agent")
    allowed = _can_access_agent(
        agent,
        ctx,
        _user_group_ids(db, ctx.workspace_id, ctx.user_id),
        set(_agent_group_ids_map(db, [agent.id]).get(agent.id, [])),
        set(_agent_user_ids_map(db, [agent.id]).get(agent.id, [])),
    )
    if not allowed:
        raise _not_found("Agent")
    if write and not can_modify_agent(agent, ctx):
        raise DomainError(
            "Only the agent creator or a workspace admin can change its knowledge.",
            error_code="FORBIDDEN",
            status_code=403,
        )
    return agent


def _load_kb(db: Session, ctx: AuthContext, kb_id: str, write: bool) -> KnowledgeBase:
    """Loads a knowledge base of the caller's workspace and checks agent-level access.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        kb_id (str): Knowledge base UUID.
        write (bool): Whether write access is required.

    Returns:
        KnowledgeBase: The knowledge base.

    Raises:
        DomainError: 404 when missing or invisible, 403 when read-only.
    """
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.workspace_id == ctx.workspace_id)
        .first()
    )
    if kb is None:
        raise _not_found("Knowledge base")
    if kb.agent_id:
        _load_agent(db, ctx, kb.agent_id, write)
    elif write and ctx.role not in {"owner", "admin"}:
        raise DomainError("Admin role required.", error_code="FORBIDDEN", status_code=403)
    return kb


def _embedding_choice(
    db: Session, ctx: AuthContext, config_id: str, model: str
) -> tuple[WorkspaceProviderConfig, dict[str, Any]]:
    """Finds an embedding model declared in a Models configuration of the workspace.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        config_id (str): Models configuration UUID.
        model (str): Embedding model name.

    Returns:
        tuple[WorkspaceProviderConfig, dict[str, Any]]: Configuration and model entry
        (``name`` and ``dimension``).

    Raises:
        DomainError: 404 when the configuration or the model does not exist.
    """
    config = (
        db.query(WorkspaceProviderConfig)
        .filter(
            WorkspaceProviderConfig.id == config_id,
            WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
        )
        .first()
    )
    if config is None:
        raise _not_found("Provider configuration")
    entry = next(
        (item for item in config.embedding_models or [] if item.get("name") == model.strip()),
        None,
    )
    if entry is None:
        raise _not_found(f"Embedding model '{model}' in Models")
    return config, entry


def _use_embedding_model(
    kb: KnowledgeBase, config: WorkspaceProviderConfig, entry: dict[str, Any]
) -> None:
    """Points a knowledge base to an embedding model of a Models configuration.

    The model name and size are copied onto the knowledge base, so indexing and search always
    use the same model.

    Args:
        kb (KnowledgeBase): Knowledge base.
        config (WorkspaceProviderConfig): Models configuration providing the key.
        entry (dict[str, Any]): Embedding model entry (``name`` and ``dimension``).

    Raises:
        DomainError: If the provider has no embedding API.
    """
    family = embedding_family(config.provider_id)
    if family is None:
        raise DomainError("This provider has no embedding models.", "VALIDATION_ERROR", 422)
    kb.embedding_provider_config_id = config.id
    kb.embedding_provider = family
    kb.embedding_model = str(entry["name"])
    kb.embedding_dim = int(entry["dimension"])


def _vision_config_id(db: Session, ctx: AuthContext, config_id: str | None) -> str | None:
    """Checks that the configuration of a chosen vision model belongs to the workspace.

    Args:
        db (Session): Database session.
        ctx (AuthContext): Caller context.
        config_id (str | None): Models configuration id, or None.

    Returns:
        str | None: The same id when valid.

    Raises:
        DomainError: 404 when the configuration is not in the workspace.
    """
    if config_id is None:
        return None
    found = (
        db.query(WorkspaceProviderConfig.id)
        .filter(
            WorkspaceProviderConfig.id == config_id,
            WorkspaceProviderConfig.workspace_id == ctx.workspace_id,
        )
        .first()
    )
    if found is None:
        raise _not_found("Provider configuration")
    return config_id


def _to_kb_response(db: Session, kb: KnowledgeBase) -> KnowledgeBaseResponse:
    """Serializes a knowledge base with its document status counters.

    Args:
        db (Session): Database session.
        kb (KnowledgeBase): Knowledge base.

    Returns:
        KnowledgeBaseResponse: Public representation.
    """
    counts = Counter(
        row[0]
        for row in db.query(KnowledgeDocument.status)
        .filter(KnowledgeDocument.knowledge_base_id == kb.id)
        .all()
    )
    response = KnowledgeBaseResponse.model_validate(kb)
    response.document_count = sum(counts.values())
    response.ready_count = counts.get("ready", 0)
    response.failed_count = counts.get("failed", 0)
    return response


def _queue_full_reindex(db: Session, kb: KnowledgeBase) -> None:
    """Drops every chunk of a knowledge base and re-queues all its documents.

    Args:
        db (Session): Database session.
        kb (KnowledgeBase): Knowledge base to rebuild.
    """
    clear_knowledge_base_index(db, kb)
    documents = (
        db.query(KnowledgeDocument).filter(KnowledgeDocument.knowledge_base_id == kb.id).all()
    )
    for document in documents:
        document.status = "pending"
        document.error_message = None
        document.chunk_count = 0
    db.commit()
    for document in documents:
        schedule_ingestion(document.id)


@router.get("", response_model=list[KnowledgeBaseResponse], summary="Get an agent's knowledge base")
def list_knowledge_bases(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
    agent_id: str,
) -> list[KnowledgeBaseResponse]:
    """Returns the knowledge base of an agent (an empty list when it has none yet).

    Args:
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        agent_id (str): Agent UUID.

    Returns:
        list[KnowledgeBaseResponse]: Zero or one knowledge base with its counters.
    """
    agent = _load_agent(db, ctx, agent_id, write=False)
    kb = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.workspace_id == ctx.workspace_id, KnowledgeBase.agent_id == agent.id)
        .first()
    )
    return [_to_kb_response(db, kb)] if kb else []


@router.post(
    "",
    response_model=KnowledgeBaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enable the knowledge base of an agent",
)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeBaseResponse:
    """Creates the single knowledge base of an agent with a model from the catalog.

    Args:
        payload (KnowledgeBaseCreate): Agent, embedding model and vision switch.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        KnowledgeBaseResponse: The created knowledge base.

    Raises:
        DomainError: 409 when the agent already has a knowledge base.
    """
    agent = _load_agent(db, ctx, payload.agent_id, write=True)
    if db.query(KnowledgeBase.id).filter_by(agent_id=agent.id).first():
        raise DomainError("This agent already has a knowledge base.", "CONFLICT", 409)
    config, entry = _embedding_choice(db, ctx, payload.provider_config_id, payload.embedding_model)
    kb = KnowledgeBase(
        workspace_id=ctx.workspace_id,
        agent_id=agent.id,
        name=f"{agent.name} documents"[:120],
        vision_enabled=payload.vision_enabled,
        vision_provider_config_id=(
            _vision_config_id(db, ctx, payload.vision_provider_config_id)
            if payload.vision_model
            else None
        ),
        vision_model=payload.vision_model,
        created_by=ctx.user_id,
    )
    _use_embedding_model(kb, config, entry)
    db.add(kb)
    db.flush()
    record_audit_event(
        db,
        "knowledge_base.created",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="knowledge_base",
        resource_id=kb.id,
        metadata={"agent_id": agent.id, "embedding_model": kb.embedding_model},
    )
    db.commit()
    db.refresh(kb)
    return _to_kb_response(db, kb)


@router.post(
    "/vision-check", response_model=VisionCheckResponse, summary="Test that a model reads images"
)
@limiter.limit("20/minute", key_func=get_rate_limit_key)
async def check_vision(
    request: Request,
    response: Response,
    payload: VisionCheckRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> VisionCheckResponse:
    """Sends a small image to a model to tell whether it can describe PDF pages.

    A failed test is reported, never refused: the builder may keep the model anyway.

    Args:
        request (Request): Incoming request, used by the rate limiter.
        response (Response): Outgoing response, receiving the rate limit headers.
        payload (VisionCheckRequest): Agent and the model to test (None for its chat model).
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        VisionCheckResponse: Whether the model read the test image, and why not.
    """
    agent = _load_agent(db, ctx, payload.agent_id, write=True)
    try:
        target = resolve_vision_choice(
            db, ctx.workspace_id, agent.id, payload.provider_config_id, payload.model
        )
    except KnowledgeConfigError as exc:
        return VisionCheckResponse(model=payload.model, reads_images=False, message=str(exc))
    try:
        await asyncio.to_thread(check_vision_model, target)
    except KnowledgeConfigError as exc:
        return VisionCheckResponse(model=target.model, reads_images=False, message=str(exc))
    return VisionCheckResponse(model=target.model, reads_images=True)


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse, summary="Get a knowledge base")
def get_knowledge_base(
    kb_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeBaseResponse:
    """Returns one knowledge base.

    Args:
        kb_id (str): Knowledge base UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        KnowledgeBaseResponse: The knowledge base.
    """
    return _to_kb_response(db, _load_kb(db, ctx, kb_id, write=False))


@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse, summary="Update a knowledge base")
def update_knowledge_base(
    kb_id: str,
    payload: KnowledgeBaseUpdate,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeBaseResponse:
    """Changes the embedding model (reindexing every document) or the vision switch.

    Args:
        kb_id (str): Knowledge base UUID.
        payload (KnowledgeBaseUpdate): Fields to change.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        KnowledgeBaseResponse: The updated knowledge base.
    """
    kb = _load_kb(db, ctx, kb_id, write=True)
    model_changed = False
    if payload.provider_config_id and payload.embedding_model:
        if (payload.provider_config_id, payload.embedding_model) != (
            kb.embedding_provider_config_id,
            kb.embedding_model,
        ):
            config, entry = _embedding_choice(
                db, ctx, payload.provider_config_id, payload.embedding_model
            )
            _use_embedding_model(kb, config, entry)
            model_changed = True
    if payload.vision_enabled is not None:
        kb.vision_enabled = payload.vision_enabled
    if "vision_model" in payload.model_fields_set:
        # [Agent Model] A null vision model means the agent's own chat model describes pages
        kb.vision_model = payload.vision_model
        kb.vision_provider_config_id = (
            _vision_config_id(db, ctx, payload.vision_provider_config_id)
            if payload.vision_model
            else None
        )
    record_audit_event(
        db,
        "knowledge_base.updated",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="knowledge_base",
        resource_id=kb.id,
        metadata={
            "name": kb.name,
            "fields": sorted(payload.model_fields_set),
            "reindexed": model_changed,
        },
    )
    db.commit()
    if model_changed:
        # [Comparable Vectors] Vectors from two models cannot be mixed in one index
        _queue_full_reindex(db, kb)
    db.refresh(kb)
    return _to_kb_response(db, kb)


@router.delete(
    "/{kb_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a knowledge base"
)
def delete_knowledge_base(
    kb_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Deletes a knowledge base with its documents, chunks and stored files.

    Args:
        kb_id (str): Knowledge base UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        Response: Empty 204 response.
    """
    kb = _load_kb(db, ctx, kb_id, write=True)
    purge_knowledge_base(db, kb)
    record_audit_event(
        db,
        "knowledge_base.deleted",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="knowledge_base",
        resource_id=kb.id,
    )
    db.delete(kb)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{kb_id}/reindex", response_model=KnowledgeBaseResponse, summary="Reindex all documents"
)
async def reindex_knowledge_base(
    kb_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeBaseResponse:
    """Rebuilds the whole index of a knowledge base from the stored original files.

    Args:
        kb_id (str): Knowledge base UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        KnowledgeBaseResponse: The knowledge base with documents back to ``pending``.
    """
    kb = _load_kb(db, ctx, kb_id, write=True)
    _queue_full_reindex(db, kb)
    db.refresh(kb)
    return _to_kb_response(db, kb)


@router.get(
    "/{kb_id}/documents",
    response_model=list[KnowledgeDocumentResponse],
    summary="List the documents of a knowledge base",
)
def list_documents(
    kb_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> list[KnowledgeDocument]:
    """Lists documents with their indexing status.

    Args:
        kb_id (str): Knowledge base UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        list[KnowledgeDocument]: Documents, newest first.
    """
    kb = _load_kb(db, ctx, kb_id, write=False)
    return (
        db.query(KnowledgeDocument)
        .filter(
            KnowledgeDocument.knowledge_base_id == kb.id,
            KnowledgeDocument.workspace_id == ctx.workspace_id,
        )
        .order_by(KnowledgeDocument.created_at.desc())
        .all()
    )


@router.post(
    "/{kb_id}/documents",
    response_model=KnowledgeUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document to a knowledge base",
)
@limiter.limit("30/minute", key_func=get_rate_limit_key)
async def upload_document(
    request: Request,
    response: Response,
    kb_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
) -> KnowledgeUploadResponse:
    """Stores a file and queues it for background indexing.

    Args:
        request (Request): Incoming request (rate limiting).
        response (Response): Outgoing response (status override for duplicates).
        kb_id (str): Knowledge base UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.
        file (UploadFile): Uploaded file.

    Returns:
        KnowledgeUploadResponse: The queued document, or the existing one for a duplicate.

    Raises:
        DomainError: On unsupported type, empty file or size limit.
    """
    kb = _load_kb(db, ctx, kb_id, write=True)
    filename = sanitize_filename(file.filename)
    file_type = FILE_TYPE_BY_EXTENSION.get(Path(filename).suffix.lower())
    if file_type is None:
        raise DomainError(
            f"Unsupported file type. Allowed: {', '.join(sorted(FILE_TYPE_BY_EXTENSION))}.",
            error_code="VALIDATION_ERROR",
            status_code=422,
        )
    max_bytes = get_settings().knowledge_max_upload_bytes
    raw_bytes = await file.read(max_bytes + 1)
    if not raw_bytes:
        raise DomainError("The file is empty.", error_code="VALIDATION_ERROR", status_code=422)
    if len(raw_bytes) > max_bytes:
        raise DomainError(
            f"The file exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            error_code="FILE_TOO_LARGE",
            status_code=413,
        )

    digest = hashlib.sha256(raw_bytes).hexdigest()
    existing = (
        db.query(KnowledgeDocument)
        .filter(
            KnowledgeDocument.knowledge_base_id == kb.id,
            KnowledgeDocument.content_sha256 == digest,
        )
        .first()
    )
    if existing is not None:
        # [Deduplication] The same bytes are already indexed in this base; nothing to redo
        response.status_code = status.HTTP_200_OK
        result = KnowledgeUploadResponse.model_validate(existing)
        result.duplicate = True
        return result

    document = KnowledgeDocument(
        workspace_id=ctx.workspace_id,
        knowledge_base_id=kb.id,
        filename=filename,
        file_type=file_type,
        mime_type=MIME_BY_FILE_TYPE[file_type],
        size_bytes=len(raw_bytes),
        content_sha256=digest,
        storage_key="",
        created_by=ctx.user_id,
    )
    db.add(document)
    db.flush()
    # [Tenant Isolation] Object keys are partitioned by workspace and knowledge base
    document.storage_key = f"knowledge/{ctx.workspace_id}/{kb.id}/{document.id}/{filename}"
    get_storage_backend().put_bytes(document.storage_key, raw_bytes, document.mime_type)
    record_audit_event(
        db,
        "knowledge_document.uploaded",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="knowledge_base",
        resource_id=kb.id,
        metadata={
            "knowledge_base": kb.name,
            "document_id": document.id,
            "filename": filename,
            "size_bytes": len(raw_bytes),
        },
    )
    db.commit()
    db.refresh(document)
    schedule_ingestion(document.id)
    return KnowledgeUploadResponse.model_validate(document)


@router.post(
    "/{kb_id}/documents/{document_id}/retry",
    response_model=KnowledgeDocumentResponse,
    summary="Retry indexing a document",
)
async def retry_document(
    kb_id: str,
    document_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeDocument:
    """Re-queues a document, typically after fixing credentials.

    Args:
        kb_id (str): Knowledge base UUID.
        document_id (str): Document UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        KnowledgeDocument: The document back to ``pending``.
    """
    kb = _load_kb(db, ctx, kb_id, write=True)
    document = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.id == document_id, KnowledgeDocument.knowledge_base_id == kb.id)
        .first()
    )
    if document is None:
        raise _not_found("Document")
    document.status = "pending"
    document.error_message = None
    db.commit()
    db.refresh(document)
    schedule_ingestion(document.id)
    return document


@router.delete(
    "/{kb_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document",
)
async def delete_document(
    kb_id: str,
    document_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Deletes a document, its chunks and its stored file.

    Args:
        kb_id (str): Knowledge base UUID.
        document_id (str): Document UUID.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        Response: Empty 204 response.
    """
    kb = _load_kb(db, ctx, kb_id, write=True)
    document = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.id == document_id, KnowledgeDocument.knowledge_base_id == kb.id)
        .first()
    )
    if document is None:
        raise _not_found("Document")
    await remove_document_chunks(kb, document.id)
    get_storage_backend().delete(document.storage_key)
    record_audit_event(
        db,
        "knowledge_document.deleted",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="knowledge_base",
        resource_id=kb.id,
        metadata={
            "knowledge_base": kb.name,
            "document_id": document.id,
            "filename": document.filename,
        },
    )
    db.delete(document)
    db.flush()
    drop_unused_vision_cache(db, kb.workspace_id, [document.content_sha256])
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{kb_id}/search",
    response_model=KnowledgeSearchResponse,
    summary="Test retrieval against a knowledge base",
)
async def test_search(
    kb_id: str,
    payload: KnowledgeSearchRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> KnowledgeSearchResponse:
    """Runs the same search an agent would, to check what it retrieves.

    Args:
        kb_id (str): Knowledge base UUID.
        payload (KnowledgeSearchRequest): Query and result count.
        ctx (AuthContext): Caller context.
        db (Session): Database session.

    Returns:
        KnowledgeSearchResponse: Ranked passages.

    Raises:
        DomainError: When the embedding provider is not configured.
    """
    kb = _load_kb(db, ctx, kb_id, write=False)
    try:
        hits = await search_knowledge(db, ctx.workspace_id, [kb.id], payload.query, payload.top_k)
    except KnowledgeConfigError as exc:
        raise DomainError(str(exc), error_code="KNOWLEDGE_CONFIG", status_code=422) from exc
    return KnowledgeSearchResponse(
        hits=[
            KnowledgeSearchHit(
                content=hit.content,
                filename=hit.filename,
                document_id=hit.document_id,
                chunk_type=hit.chunk_type,
                page_number=hit.page_number,
                page_end=hit.page_end,
                sheet=hit.sheet,
                score=hit.score,
            )
            for hit in hits
        ]
    )
