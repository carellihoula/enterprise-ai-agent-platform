"""Unit tests for conversation session service and API endpoints.

This module validates session CRUD operations, message persistence, history retrieval,
and HTTP error handling for non-existent session lookups.
"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.core.database import SessionLocal, init_db
from app.core.errors import DomainError
from app.providers.llm.base import ModelResponse, TokenUsage
from app.services.session_service import SessionService


@pytest.fixture(autouse=True)
def setup_database() -> None:
    """Fixture to ensure clean database tables for each test execution."""
    init_db()


def test_session_service_crud() -> None:
    """Tests core CRUD operations in SessionService directly."""
    db = SessionLocal()
    try:
        service = SessionService(db)

        # 1. Create Session
        session = service.create_session(title="Test Session")
        assert session.id is not None
        assert session.title == "Test Session"
        session_id = session.id

        # 2. Add Messages
        msg1 = service.add_message(session_id, "user", "Hello AI")
        assert msg1.id is not None
        assert msg1.role == "user"
        assert msg1.content == "Hello AI"

        msg2 = service.add_message(session_id, "assistant", "Hello human")
        assert msg2.role == "assistant"
        assert msg2.content == "Hello human"

        # 3. Retrieve Session
        retrieved = service.get_session(session_id)
        assert len(retrieved.messages) == 2
        assert retrieved.messages[0].content == "Hello AI"
        assert retrieved.messages[1].content == "Hello human"

        # 4. List Sessions
        sessions = service.list_sessions()
        assert len(sessions) >= 1
        assert any(s.id == session_id for s in sessions)

        # 5. Delete Session
        deleted = service.delete_session(session_id)
        assert deleted is True

        # 6. Verify NotFound
        with pytest.raises(DomainError) as exc_info:
            service.get_session(session_id)
        assert exc_info.value.error_code == "SESSION_NOT_FOUND"
    finally:
        db.close()


def test_sessions_api_endpoints(api_client: TestClient) -> None:
    """Tests /api/v1/sessions API endpoints (create, list, get, delete)."""
    # 1. Create Session via POST /api/v1/sessions
    create_res = api_client.post("/api/v1/sessions", json={"title": "API Test Session"})
    assert create_res.status_code == status.HTTP_201_CREATED
    data = create_res.json()
    assert data["title"] == "API Test Session"
    session_id = data["id"]

    # 2. List Sessions via GET /api/v1/sessions
    list_res = api_client.get("/api/v1/sessions")
    assert list_res.status_code == status.HTTP_200_OK
    sessions = list_res.json()
    assert any(s["id"] == session_id for s in sessions)

    # 3. Get Session Details via GET /api/v1/sessions/{session_id}
    get_res = api_client.get(f"/api/v1/sessions/{session_id}")
    assert get_res.status_code == status.HTTP_200_OK
    detail = get_res.json()
    assert detail["id"] == session_id
    assert detail["messages"] == []

    # 4. Delete Session via DELETE /api/v1/sessions/{session_id}
    del_res = api_client.delete(f"/api/v1/sessions/{session_id}")
    assert del_res.status_code == status.HTTP_204_NO_CONTENT

    # 5. Confirm 404 for deleted session
    get_404_res = api_client.get(f"/api/v1/sessions/{session_id}")
    assert get_404_res.status_code == status.HTTP_404_NOT_FOUND


def test_chat_with_session_persistence(api_client: TestClient) -> None:
    """Tests /api/v1/chat integration with session history loading and persistence."""
    # 1. Create session
    create_res = api_client.post("/api/v1/sessions", json={"title": "Chat Persistence Session"})
    session_id = create_res.json()["id"]

    # 2. Mock ProviderAdapterRegistry.get_provider to return deterministic response
    with patch("app.api.v1.chat.ProviderAdapterRegistry.get_provider") as mock_get_provider:
        mock_instance = AsyncMock()
        mock_instance.generate.return_value = ModelResponse(
            content="I am an AI assistant.",
            model_name="gpt-4o",
            usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            finish_reason="stop",
        )
        mock_get_provider.return_value = mock_instance

        # Send chat request attached to session_id
        chat_res = api_client.post(
            "/api/v1/chat",
            json={
                "session_id": session_id,
                "provider_name": "mock",
                "model_name": "gpt-4o",
                "messages": [{"role": "user", "content": "Who are you?"}],
            },
        )
        assert chat_res.status_code == status.HTTP_200_OK
        assert chat_res.json()["session_id"] == session_id

    # 3. Check session history now contains user question and assistant answer
    get_res = api_client.get(f"/api/v1/sessions/{session_id}")
    assert get_res.status_code == status.HTTP_200_OK
    messages = get_res.json()["messages"]
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "Who are you?"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "I am an AI assistant."


def test_rewind_drops_later_turns_and_keeps_the_question_files() -> None:
    """Regenerate and edit cut the conversation at a question without losing its files."""
    from app.models.entities import ChatAttachment
    from app.services.session_rewind import rewind_session

    db = SessionLocal()
    try:
        service = SessionService(db)
        session = service.create_session(title="Rewind")
        service.add_message(session.id, "user", "First question")
        service.add_message(session.id, "assistant", "First answer")
        question = service.add_message(session.id, "user", "Second question")
        service.add_message(session.id, "assistant", "Second answer")
        db.add(
            ChatAttachment(
                session_id=session.id,
                message_id=question.id,
                filename="notes.txt",
                mime_type="text/plain",
                size_bytes=4,
            )
        )
        service.update_rolling_summary(session.id, "Summary of all four messages", 3)
        session = service.get_session(session.id)

        # [Contract] The cut must start at a question, never in the middle of a turn
        with pytest.raises(DomainError):
            rewind_session(db, session, 1)

        kept = rewind_session(db, session, 2)
        assert [a.filename for a in kept] == ["notes.txt"]
        assert kept[0].message_id is None and kept[0].session_id == session.id

        session = service.get_session(session.id)
        assert [m.content for m in session.messages] == ["First question", "First answer"]
        # [Consistency] The summary covered dropped messages, so it must be forgotten
        assert session.rolling_summary is None and session.summary_message_count == 0

        # [Failed Turn] Nothing persisted past the end: rewinding there is a no-op
        assert rewind_session(db, session, 2) == []
        service.delete_session(session.id)
    finally:
        db.close()


def test_start_fresh_stops_sending_the_history() -> None:
    """After "Start fresh", the agent only gets the new question, not the old messages."""
    from app.api.v1.chat import _prepare_messages_context
    from app.providers.llm.base import ChatMessage, MessageRole
    from app.services.session_context import reset_context

    db = SessionLocal()
    try:
        service = SessionService(db)
        session = service.create_session(title="Fresh")
        service.add_message(session.id, "user", "My secret project is Falcon")
        service.add_message(session.id, "assistant", "Noted: Falcon")
        reset_context(db, service.get_session(session.id), "all")

        question = [ChatMessage(role=MessageRole.USER, content="What is my project?")]
        sent, _, _ = _prepare_messages_context(question, session.id, db)
        assert [m.content for m in sent if m.role != MessageRole.SYSTEM] == ["What is my project?"]
        assert not any("Falcon" in m.content for m in sent)
        # [Display] The messages stay in the conversation; only the context forgets them
        assert len(service.get_session(session.id).messages) == 2
        service.delete_session(session.id)
    finally:
        db.close()


def test_a_conversation_keeps_the_agent_it_started_with(api_client: TestClient) -> None:
    """Another agent cannot take over a conversation; a conversation without one gets bound.

    Args:
        api_client (TestClient): Authenticated client, used to create two real agents.
    """
    from app.api.v1.chat import _prepare_messages_context
    from app.providers.llm.base import ChatMessage, MessageRole

    db = SessionLocal()
    try:
        service = SessionService(db)
        session = service.create_session(title="Bound")
        question = [ChatMessage(role=MessageRole.USER, content="Hi")]
        model = {"provider_id": "openai", "model_name": "gpt-4o-mini"}
        first_agent, other_agent = (
            api_client.post(
                "/api/v1/agents", json={"name": name, "instructions": "Hi", "model": model}
            ).json()["id"]
            for name in ("Bound first", "Bound other")
        )

        _prepare_messages_context(question, session.id, db, agent_id=first_agent)
        assert service.get_session(session.id).agent_id == first_agent

        with pytest.raises(DomainError) as refused:
            _prepare_messages_context(question, session.id, db, agent_id=other_agent)
        assert refused.value.status_code == 409
        service.delete_session(session.id)
    finally:
        db.close()


def test_context_total_comes_from_the_provider_usage() -> None:
    """The panel's total is what the provider billed; exact sections leave the rest to tools."""
    from app.models.entities import current_utc_time
    from app.models.observability import LlmCall
    from app.services.session_context import snapshot_with_reported_usage
    from tests.conftest import ensure_test_tenant_in_db

    ctx = ensure_test_tenant_in_db(SessionLocal)
    db = SessionLocal()
    try:
        service = SessionService(db)
        session = service.create_session(title="Usage")
        captured = current_utc_time()
        session.workspace_id = ctx.workspace_id
        session.context_snapshot = {
            "captured_at": captured.isoformat(),
            "counting": "exact",
            "used_tokens": 130,
            "sections": [
                {"key": "instructions", "label": "System prompt", "tokens": 100},
                {"key": "tools", "label": "Tools", "tokens": 20},
                {"key": "question", "label": "Question", "tokens": 10},
            ],
        }
        db.add(
            LlmCall(
                workspace_id=ctx.workspace_id,
                session_id=session.id,
                provider_id="gemini",
                model="gemini-test",
                input_tokens=500,
                started_at=captured,
            )
        )
        db.commit()

        shown = snapshot_with_reported_usage(db, service.get_session(session.id))
        assert shown is not None and shown["used_tokens"] == 500
        tools = next(s for s in shown["sections"] if s["key"] == "tools")
        # [Remainder] 500 billed - 100 instructions - 10 question = 390 for tool schemas
        assert tools["tokens"] == 390
        db.query(LlmCall).filter(LlmCall.session_id == session.id).delete()
        db.commit()
        service.delete_session(session.id)
    finally:
        db.close()
