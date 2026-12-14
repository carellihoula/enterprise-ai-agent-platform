"""Critical test: a private agent never answers someone it is not shared with."""

import uuid
from dataclasses import replace

from fastapi.testclient import TestClient

from app.core.auth import get_auth_context
from app.core.database import SessionLocal
from app.core.permissions import resolve_role_permissions
from app.main import app
from app.models.entities import Agent
from tests.conftest import ensure_test_tenant_in_db


def test_private_agent_refuses_a_member_who_knows_its_id() -> None:
    """Knowing a private agent's id is not enough to chat with it."""
    owner = ensure_test_tenant_in_db(SessionLocal)
    with SessionLocal() as db:
        agent = Agent(
            workspace_id=owner.workspace_id,
            created_by=owner.user_id,
            name=f"Private {uuid.uuid4().hex[:8]}",
            instructions="x",
            provider_id="openai",
            model_name="gpt-test",
            visibility="private",
        )
        db.add(agent)
        db.commit()
        agent_id = agent.id
    member = replace(
        owner,
        user_id=str(uuid.uuid4()),
        role="member",
        permissions=resolve_role_permissions("member"),
    )
    app.dependency_overrides[get_auth_context] = lambda: member
    try:
        response = TestClient(app).post(
            "/api/v1/chat",
            json={"agent_id": agent_id, "messages": [{"role": "user", "content": "Hi"}]},
        )
        assert response.status_code == 404, response.text
    finally:
        app.dependency_overrides.pop(get_auth_context, None)
        with SessionLocal() as db:
            db.query(Agent).filter(Agent.id == agent_id).delete()
            db.commit()
