"""API endpoints for managing conversation sessions and retrieving session history.

This module provides FastAPI routes for creating, listing, retrieving, and deleting
conversation sessions, as well as viewing message history within a session.
"""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.attachments import AttachmentResponse
from app.api.v1.chat import session_memory_lock
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.models.entities import ConversationSession
from app.services.agent_runs import active_run_id
from app.services.session_context import (
    ContextResetTarget,
    reset_context,
    snapshot_with_reported_usage,
)
from app.services.session_rewind import rewind_session
from app.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["Sessions"])


class CreateSessionRequest(BaseModel):
    """Data model representing a request payload to create a new conversation session.

    Attributes:
        title (str | None): Optional title for the conversation session.
        agent_id (str | None): Optional associated agent identifier.
    """

    title: str | None = Field(default=None, description="Optional conversation session title")
    agent_id: str | None = Field(default=None, description="Optional associated agent identifier")


class SessionMessageResponse(BaseModel):
    """Data model representing a single message response inside a conversation session.

    Attributes:
        id (str): Unique UUID string identifier of the message.
        session_id (str): Target session UUID string identifier.
        role (str): Message author role (system, user, assistant, tool).
        content (str): Textual content of the message.
        created_at (datetime): Timestamp when the message was created.
    """

    id: str = Field(description="Unique message identifier")
    session_id: str = Field(description="Parent session identifier")
    role: str = Field(description="Role of the message author")
    content: str = Field(description="Textual content of the message")
    trace_steps: list[dict[str, Any]] | None = Field(
        default=None, description="Persisted reasoning and tool execution trace steps"
    )
    attachments: list[AttachmentResponse] = Field(
        default_factory=list, description="Attached files or images associated with this message"
    )
    created_at: datetime = Field(description="Timestamp when message was created")


class SessionResponse(BaseModel):
    """Data model representing a conversation session summary response.

    Attributes:
        id (str): Unique UUID string identifier of the session.
        title (str): Title or summary of the conversation session.
        agent_id (str | None): Associated agent identifier.
        created_at (datetime): Timestamp when session was created.
        updated_at (datetime): Timestamp when session was last updated.
    """

    id: str = Field(description="Unique session identifier")
    title: str = Field(description="Session title")
    agent_id: str | None = Field(default=None, description="Associated agent identifier")
    created_at: datetime = Field(description="Timestamp when session was created")
    updated_at: datetime = Field(description="Timestamp when session was last updated")


class SessionDetailResponse(SessionResponse):
    """Data model representing a conversation session with its complete message history.

    Attributes:
        messages (list[SessionMessageResponse]): List of messages in the session.
    """

    messages: list[SessionMessageResponse] = Field(
        default_factory=list, description="Ordered list of session messages"
    )


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    request: CreateSessionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> SessionResponse:
    """Endpoint to create a new private conversation session inside the active workspace."""
    service = SessionService(db)
    session = service.create_session(title=request.title, agent_id=request.agent_id)
    session.workspace_id = ctx.workspace_id
    session.user_id = ctx.user_id
    db.commit()
    db.refresh(session)
    return SessionResponse(
        id=session.id,
        title=session.title,
        agent_id=session.agent_id,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


@router.get("", response_model=list[SessionResponse], status_code=status.HTTP_200_OK)
async def list_sessions(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> list[SessionResponse]:
    """Lists the authenticated user's conversation sessions in the active workspace."""
    sessions = (
        db.query(ConversationSession)
        .filter(
            ConversationSession.workspace_id == ctx.workspace_id,
            ConversationSession.user_id == ctx.user_id,
        )
        .order_by(ConversationSession.updated_at.desc())
        .all()
    )
    return [
        SessionResponse(
            id=s.id,
            title=s.title,
            agent_id=s.agent_id,
            created_at=s.created_at,
            updated_at=s.updated_at,
        )
        for s in sessions
    ]


@router.get("/{session_id}", response_model=SessionDetailResponse, status_code=status.HTTP_200_OK)
async def get_session(
    session_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> SessionDetailResponse:
    """Retrieves a detailed conversation session owned by the authenticated user."""
    service = SessionService(db)
    session = service.get_session(session_id)
    if session.workspace_id != ctx.workspace_id or session.user_id != ctx.user_id:
        raise DomainError(f"Session with id '{session_id}' not found.", status_code=404)
    return SessionDetailResponse(
        id=session.id,
        title=session.title,
        agent_id=session.agent_id,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=[
            SessionMessageResponse(
                id=m.id,
                session_id=m.session_id,
                role=m.role,
                content=m.content,
                trace_steps=m.trace_steps,
                attachments=[
                    AttachmentResponse.model_validate(att)
                    for att in (getattr(m, "attachments", None) or [])
                ],
                created_at=m.created_at,
            )
            for m in session.messages
        ],
    )


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Deletes a conversation session owned by the authenticated user."""
    service = SessionService(db)
    session = service.get_session(session_id)
    if session.workspace_id != ctx.workspace_id or session.user_id != ctx.user_id:
        raise DomainError(f"Session with id '{session_id}' not found.", status_code=404)
    service.delete_session(session_id)


class RewindSessionRequest(BaseModel):
    """Request to drop a conversation from one of its questions onwards.

    Attributes:
        keep_count (int): Number of earliest messages to keep; the message at this position
            must be a user question.
    """

    keep_count: int = Field(ge=0, description="Number of earliest messages to keep")


class RewindSessionResponse(BaseModel):
    """Result of a rewind.

    Attributes:
        attachments (list[AttachmentResponse]): Attachments of the rewound question, to send
            with it again.
    """

    attachments: list[AttachmentResponse] = Field(default_factory=list)


@router.post(
    "/{session_id}/rewind", response_model=RewindSessionResponse, status_code=status.HTTP_200_OK
)
async def rewind_conversation(
    session_id: str,
    payload: RewindSessionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> RewindSessionResponse:
    """Drops a conversation from one question onwards, to regenerate or edit that question.

    Args:
        session_id (str): Conversation UUID.
        payload (RewindSessionRequest): How many earliest messages to keep.
        ctx (AuthContext): Authenticated caller; must own the conversation.
        db (Session): Database session.

    Returns:
        RewindSessionResponse: Attachments to send again with the question.

    Raises:
        DomainError: 404 if the conversation is not the caller's, 409 while a turn is still
            running or when the cut does not start at a question.
    """
    session = SessionService(db).get_session(session_id)
    if session.workspace_id != ctx.workspace_id or session.user_id != ctx.user_id:
        raise DomainError(f"Session with id '{session_id}' not found.", status_code=404)
    # [Race Guard] A running turn would persist its answer after the cut
    if active_run_id(session_id, ctx.workspace_id, ctx.user_id):
        raise DomainError("Wait for the current answer to finish first.", status_code=409)
    # [Consistency] Waits for a background summary of the previous turn before cutting
    async with session_memory_lock(session_id):
        kept = rewind_session(db, session, payload.keep_count)
    return RewindSessionResponse(
        attachments=[AttachmentResponse.model_validate(att) for att in kept]
    )


class ContextResetRequest(BaseModel):
    """Request to clear a part of what the conversation sends to its agent.

    Attributes:
        target (str): "summary", "working_state" or "all" (start fresh).
    """

    target: ContextResetTarget


class ConversationContextResponse(BaseModel):
    """What a conversation sends to its agent.

    Attributes:
        snapshot (dict[str, Any] | None): Breakdown of the context sent with the latest turn.
        rolling_summary (str | None): Current summary of older messages.
        summary_message_count (int): Earliest messages folded into the summary.
        working_state (dict[str, Any]): Facts kept from tool results.
        total_messages (int): Messages in the conversation.
        context_start (int): Earliest messages cleared from the context.
    """

    snapshot: dict[str, Any] | None
    rolling_summary: str | None
    summary_message_count: int
    working_state: dict[str, Any]
    total_messages: int
    context_start: int


def _owned_session(db: Session, session_id: str, ctx: AuthContext) -> ConversationSession:
    """Loads a conversation of the caller, hiding other users' ones.

    Args:
        db (Session): Database session.
        session_id (str): Conversation UUID.
        ctx (AuthContext): Authenticated caller.

    Returns:
        ConversationSession: The conversation.

    Raises:
        DomainError: 404 if it does not exist or belongs to someone else.
    """
    session = SessionService(db).get_session(session_id)
    if session.workspace_id != ctx.workspace_id or session.user_id != ctx.user_id:
        raise DomainError(f"Session with id '{session_id}' not found.", status_code=404)
    return session


def _context_of(db: Session, session: ConversationSession) -> ConversationContextResponse:
    """Builds the context view of a conversation.

    Args:
        db (Session): Database session, to read the turn's reported usage.
        session (ConversationSession): The conversation.

    Returns:
        ConversationContextResponse: Latest snapshot and the current kept state.
    """
    return ConversationContextResponse(
        snapshot=snapshot_with_reported_usage(db, session),
        rolling_summary=session.rolling_summary,
        summary_message_count=session.summary_message_count or 0,
        working_state=session.working_state or {},
        total_messages=len(session.messages),
        context_start=session.context_start or 0,
    )


@router.get(
    "/{session_id}/context",
    response_model=ConversationContextResponse,
    status_code=status.HTTP_200_OK,
)
async def get_conversation_context(
    session_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_READ.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationContextResponse:
    """Shows what the conversation sends to its agent and how full that context is.

    Args:
        session_id (str): Conversation UUID.
        ctx (AuthContext): Authenticated caller; must own the conversation.
        db (Session): Database session.

    Returns:
        ConversationContextResponse: Latest snapshot and the current kept state.
    """
    return _context_of(db, _owned_session(db, session_id, ctx))


@router.post(
    "/{session_id}/context/reset",
    response_model=ConversationContextResponse,
    status_code=status.HTTP_200_OK,
)
async def reset_conversation_context(
    session_id: str,
    payload: ContextResetRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SESSIONS_WRITE.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ConversationContextResponse:
    """Clears the summary, the working state, or the whole history from the context.

    Args:
        session_id (str): Conversation UUID.
        payload (ContextResetRequest): Part to clear.
        ctx (AuthContext): Authenticated caller; must own the conversation.
        db (Session): Database session.

    Returns:
        ConversationContextResponse: The context after the reset.

    Raises:
        DomainError: 409 while a turn is still running.
    """
    session = _owned_session(db, session_id, ctx)
    # [Race Guard] A running turn would write its summary and state after the reset
    if active_run_id(session_id, ctx.workspace_id, ctx.user_id):
        raise DomainError("Wait for the current answer to finish first.", status_code=409)
    async with session_memory_lock(session_id):
        reset_context(db, session, payload.target)
    db.refresh(session)
    return _context_of(db, session)
