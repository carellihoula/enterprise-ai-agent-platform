"""Records and resets what a conversation sends to its agent.

Each turn stores a breakdown of the context it sent (see `app.engine.context_snapshot`), and
users can clear the parts the system keeps between turns: the rolling summary, the working
state, or the whole history ("Start fresh").
"""

import logging
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.engine.context_snapshot import build_context_snapshot
from app.models.entities import ConversationSession
from app.providers.llm.base import ChatMessage

logger = logging.getLogger(__name__)

ContextResetTarget = Literal["summary", "working_state", "all"]


def record_context_snapshot(
    db: Session,
    session_id: str | None,
    *,
    system_prompt: str | None,
    tools: list[Any] | None,
    full_messages: list[ChatMessage],
    request_count: int,
    memories: list[Any],
    history_budget: int,
    max_output_tokens: int | None,
    model_name: str | None,
) -> None:
    """Stores the breakdown of the context sent with the current turn.

    Never fails the turn: a snapshot is a diagnostic, so errors are logged and skipped.

    Args:
        db (Session): Request database session.
        session_id (str | None): Conversation of the turn; nothing is stored without one.
        system_prompt (str | None): Agent instructions with their catalogs.
        tools (list[Any] | None): Tools bound for the turn.
        full_messages (list[ChatMessage]): Messages sent, system blocks included.
        request_count (int): Number of trailing messages that are the new question.
        memories (list[Any]): Long-term memories retrieved for the question.
        history_budget (int): Token budget left for past messages.
        max_output_tokens (int | None): Requested answer length.
        model_name (str | None): Model answering the turn.
    """
    if not session_id:
        return
    try:
        session = db.get(ConversationSession, session_id)
        if session is None:
            return
        session.context_snapshot = build_context_snapshot(
            system_prompt=system_prompt,
            tools=tools,
            full_messages=full_messages,
            request_count=request_count,
            memories=memories,
            history_budget=history_budget,
            max_output_tokens=max_output_tokens,
            total_messages=len(session.messages),
            summary_message_count=session.summary_message_count or 0,
            context_start=session.context_start or 0,
            model_name=model_name,
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(f"[ContextSnapshot] Skipped for session {session_id}: {exc}")


def mark_snapshot_outdated(session: ConversationSession) -> None:
    """Flags the stored snapshot as older than the conversation's current state.

    Args:
        session (ConversationSession): Conversation whose context just changed (uncommitted).
    """
    if session.context_snapshot:
        # [Change Tracking] JSON columns only persist a new object, not an in-place edit
        session.context_snapshot = {**session.context_snapshot, "outdated": True}


def reset_context(db: Session, session: ConversationSession, target: ContextResetTarget) -> None:
    """Clears a part of what the conversation keeps sending to the agent.

    Args:
        db (Session): Active database session.
        session (ConversationSession): Conversation owned by the caller.
        target (ContextResetTarget): "summary" forgets the rolling summary, so older messages
            are sent as they are again until a new summary is written; "working_state" forgets
            the facts kept from tool results; "all" keeps the messages on screen but stops
            sending any of them.

    Raises:
        DomainError: If the target is unknown.
    """
    if target == "summary":
        session.rolling_summary = None
        session.summary_message_count = session.context_start or 0
    elif target == "working_state":
        session.working_state = {}
    elif target == "all":
        total = len(session.messages)
        # [Start Fresh] Counting every message as summarized keeps the summarizer from
        # folding them back in, and context_start keeps their tool results out
        session.context_start = total
        session.summary_message_count = total
        session.rolling_summary = None
        session.working_state = {}
    else:
        raise DomainError(f"Unknown context part '{target}'.", status_code=422)
    mark_snapshot_outdated(session)
    db.commit()
