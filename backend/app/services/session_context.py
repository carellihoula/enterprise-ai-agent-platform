"""Records and resets what a conversation sends to its agent.

Each turn stores a breakdown of the context it sent (see `app.engine.context_snapshot`), and
users can clear the parts the system keeps between turns: the rolling summary, the working
state, or the whole history ("Start fresh").
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.errors import DomainError
from app.engine.context_snapshot import build_context_snapshot
from app.engine.short_term_memory import prompt_budget_for
from app.engine.token_counting import exact_token_counter
from app.models.entities import ConversationSession, current_utc_time
from app.models.observability import LlmCall
from app.providers.llm.base import ChatMessage
from app.services.model_catalog import find_model

logger = logging.getLogger(__name__)

ContextResetTarget = Literal["summary", "working_state", "all"]

# [Task Anchors] Background counting tasks are kept referenced until they finish
_COUNTING_TASKS: set[asyncio.Task[None]] = set()


def _context_window(provider_id: str | None, model_name: str | None) -> int | None:
    """Returns the model's context window from the catalog.

    Args:
        provider_id (str | None): Provider of the model.
        model_name (str | None): Model answering the turn.

    Returns:
        int | None: Window in tokens, or None when the catalog does not know the model.
    """
    entry = find_model(provider_id, model_name) if provider_id and model_name else None
    return entry.context_window if entry else None


def record_context_snapshot(
    db: Session,
    session_id: str | None,
    *,
    base_prompt: str | None,
    prompt_with_skills: str | None,
    system_prompt: str | None,
    tools: list[Any] | None,
    full_messages: list[ChatMessage],
    request_count: int,
    memories: list[Any],
    history_budget: int,
    max_output_tokens: int | None,
    model_name: str | None,
    chat_model: Any | None = None,
    provider_id: str | None = None,
) -> None:
    """Stores the breakdown of the context sent with the current turn.

    The breakdown is estimated first, then recounted in the background with the model's own
    tokenizer when its provider has one, so the turn never waits for counting.
    Never fails the turn: a snapshot is a diagnostic, so errors are logged and skipped.

    Args:
        db (Session): Request database session.
        session_id (str | None): Conversation of the turn; nothing is stored without one.
        base_prompt (str | None): Agent instructions alone.
        prompt_with_skills (str | None): Instructions followed by the skills catalog.
        system_prompt (str | None): Full system prompt with its catalogs.
        tools (list[Any] | None): Tools bound for the turn.
        full_messages (list[ChatMessage]): Messages sent, system blocks included.
        request_count (int): Number of trailing messages that are the new question.
        memories (list[Any]): Long-term memories retrieved for the question.
        history_budget (int): Token budget left for past messages.
        max_output_tokens (int | None): Requested answer length.
        model_name (str | None): Model answering the turn.
        chat_model (Any | None, optional): LangChain model of the turn, for exact counts.
        provider_id (str | None, optional): Provider of the model.
    """
    if not session_id:
        return
    try:
        session = db.get(ConversationSession, session_id)
        if session is None:
            return
        captured_at = current_utc_time().isoformat()
        snapshot, texts = build_context_snapshot(
            base_prompt=base_prompt,
            prompt_with_skills=prompt_with_skills,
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
            captured_at=captured_at,
            budget_tokens=prompt_budget_for(provider_id, model_name),
            context_window=_context_window(provider_id, model_name),
        )
        session.context_snapshot = snapshot
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(f"[ContextSnapshot] Skipped for session {session_id}: {exc}")
        return

    counter = exact_token_counter(chat_model, provider_id) if chat_model is not None else None
    if counter is None:
        return
    try:
        task = asyncio.get_running_loop().create_task(
            asyncio.to_thread(_store_exact_counts, session_id, captured_at, counter, texts)
        )
    except RuntimeError:
        return
    _COUNTING_TASKS.add(task)
    task.add_done_callback(_COUNTING_TASKS.discard)


def _store_exact_counts(
    session_id: str, captured_at: str, counter: Callable[[str], int], texts: dict[str, str]
) -> None:
    """Replaces a snapshot's estimated section sizes with the model's tokenizer counts.

    Args:
        session_id (str): Conversation of the snapshot.
        captured_at (str): Timestamp identifying the snapshot; a newer one is left untouched.
        counter (Callable[[str], int]): Exact counter of the conversation's model.
        texts (dict[str, str]): Full text of each section, keyed like the sections.
    """
    try:
        counts = {key: counter(text) for key, text in texts.items()}
    except Exception as exc:
        logger.info(f"[ContextSnapshot] Exact counting unavailable for {session_id}: {exc}")
        return
    db = SessionLocal()
    try:
        session = db.get(ConversationSession, session_id)
        snapshot = session.context_snapshot if session else None
        if session is None or not snapshot or snapshot.get("captured_at") != captured_at:
            return
        sections = [
            {**sec, "tokens": counts.get(sec["key"], sec["tokens"])} for sec in snapshot["sections"]
        ]
        # [Change Tracking] JSON columns only persist a new object, not an in-place edit
        session.context_snapshot = {
            **snapshot,
            "sections": sections,
            "counting": "exact",
            "used_tokens": sum(int(sec["tokens"]) for sec in sections),
        }
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(f"[ContextSnapshot] Could not store exact counts for {session_id}: {exc}")
    finally:
        db.close()


def snapshot_with_reported_usage(
    db: Session, session: ConversationSession
) -> dict[str, Any] | None:
    """Completes a snapshot with the input size the provider reported for that turn.

    The provider's usage is the true size of what was sent. With exact section counts, the
    tools (whose schemas each provider serializes its own way) get the remainder; with
    estimated ones, every section is scaled so the parts add up to the reported total.

    Args:
        db (Session): Database session.
        session (ConversationSession): Conversation owned by the caller.

    Returns:
        dict[str, Any] | None: The snapshot to show, or None when no turn was recorded.
    """
    snapshot = session.context_snapshot
    if not snapshot or not snapshot.get("captured_at"):
        return snapshot
    query = db.query(LlmCall).filter(
        LlmCall.session_id == session.id,
        LlmCall.kind == "chat",
        LlmCall.started_at >= datetime.fromisoformat(snapshot["captured_at"]),
    )
    if session.agent_id:
        query = query.filter(LlmCall.agent_id == session.agent_id)
    first_call = query.order_by(LlmCall.started_at.asc()).first()
    if first_call is None or first_call.usage_estimated or first_call.input_tokens <= 0:
        return snapshot

    reported = int(first_call.input_tokens)
    sections = [dict(sec) for sec in snapshot["sections"]]
    if snapshot.get("counting") == "exact":
        others = sum(int(sec["tokens"]) for sec in sections if sec["key"] != "tools")
        for sec in sections:
            if sec["key"] == "tools":
                sec["tokens"] = max(0, reported - others)
        counting = "exact"
    else:
        estimated = sum(int(sec["tokens"]) for sec in sections) or 1
        for sec in sections:
            sec["tokens"] = round(int(sec["tokens"]) * reported / estimated)
        counting = "scaled"
    return {
        **snapshot,
        "sections": sections,
        "counting": counting,
        "used_tokens": reported,
        "reported_input_tokens": reported,
    }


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
