"""Rewinds a conversation to an earlier question, for regenerating or editing it.

Regenerating an answer and editing a past question both drop the conversation from one user
message onwards and send that message again. The rest of the session state (rolling summary,
working state, attachment files) must forget the dropped turns too, or the agent would still
"remember" messages the user can no longer see.
"""

from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.engine.short_term_memory import extract_working_state_updates
from app.models.entities import ChatAttachment, ConversationSession, SessionMessage
from app.services.session_context import mark_snapshot_outdated
from app.services.storage_service import get_storage_backend


def rewind_session(
    db: Session, session: ConversationSession, keep_count: int
) -> list[ChatAttachment]:
    """Deletes every message from position ``keep_count`` onwards.

    The message at ``keep_count`` must be a user message: it is the question about to be sent
    again. Its attachments are kept and detached from it so they can go along with the resent
    question; attachments of later messages are deleted with their stored files.

    Args:
        db (Session): Active database session.
        session (ConversationSession): Conversation owned by the caller.
        keep_count (int): Number of earliest messages to keep.

    Returns:
        list[ChatAttachment]: Attachments of the rewound question, to send with it again. Empty
            when nothing was deleted (e.g. the failed turn was never persisted).

    Raises:
        DomainError: If ``keep_count`` is negative, or the first deleted message is not a
            user question.
    """
    if keep_count < 0:
        raise DomainError("keep_count must be zero or more.", status_code=422)
    messages: list[SessionMessage] = list(session.messages)
    dropped = messages[keep_count:]
    if not dropped:
        return []
    question = dropped[0]
    if question.role != "user":
        raise DomainError(
            "A conversation can only be rewound from one of your questions.", status_code=409
        )

    kept_attachments = list(question.attachments)
    # [Orphan Cascade] Detaching through the relationship would delete the rows, so the
    # question's attachments are unlinked in SQL and keep only their session
    db.query(ChatAttachment).filter(ChatAttachment.message_id == question.id).update(
        {"message_id": None}, synchronize_session=False
    )
    db.expire(question, ["attachments"])
    storage_keys = [
        att.storage_path for msg in dropped[1:] for att in msg.attachments if att.storage_path
    ]
    for msg in dropped:
        db.delete(msg)

    remaining = messages[:keep_count]
    # [Consistency] A summary covering dropped turns would leak them back into the context;
    # it is rebuilt from the remaining messages by the next turns
    session.context_start = min(session.context_start or 0, len(remaining))
    if (session.summary_message_count or 0) > len(remaining):
        session.rolling_summary = None
        session.summary_message_count = session.context_start
    mark_snapshot_outdated(session)
    state: dict[str, object] = {}
    # [Start Fresh] Turns cleared from the context do not feed the working state back
    for msg in remaining[session.context_start :]:
        if msg.role == "assistant" and msg.trace_steps:
            state = extract_working_state_updates(msg.trace_steps, existing_state=state)
    session.working_state = state
    db.commit()
    db.expire(session, ["messages"])

    if storage_keys:
        storage = get_storage_backend()
        for key in storage_keys:
            storage.delete(key)
    for att in kept_attachments:
        db.refresh(att)
    return kept_attachments
