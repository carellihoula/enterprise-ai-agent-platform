"""Critical tests for the self-hosted first-run setup and database preparation."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import setup as setup_api
from app.core.database import SessionLocal
from app.models.auth import User, Workspace, WorkspaceMember


def _payload(email: str) -> dict[str, str]:
    """Builds a setup request."""
    return {
        "organization_name": "Acme Corp",
        "full_name": "Ada Admin",
        "email": email,
        "password": "a-long-password-123",
    }


def test_setup_is_refused_outside_self_hosted(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A SaaS instance never offers the first-run setup."""
    # [Isolation] The developer's .env may run the instance in either mode
    monkeypatch.setenv("DEPLOYMENT_MODE", "saas")
    response = api_client.post("/api/v1/auth/setup", json=_payload("x@example.com"))
    assert response.status_code == 404
    assert api_client.get("/api/v1/auth/bootstrap-status").json()["needs_setup"] is False


def test_setup_creates_the_first_admin_once(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On an empty self-hosted instance the first admin is created and signed in; then never again."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "self_hosted")
    email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    # [Empty Instance] The shared test database already has accounts
    monkeypatch.setattr(setup_api, "instance_needs_setup", lambda db: True)
    try:
        created = api_client.post("/api/v1/auth/setup", json=_payload(email))
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["access_token"] and body["user"]["is_superadmin"] is True
        assert body["workspaces"][0]["name"] == "Acme Corp"

        monkeypatch.undo()
        monkeypatch.setenv("DEPLOYMENT_MODE", "self_hosted")
        again = api_client.post("/api/v1/auth/setup", json=_payload(f"other-{email}"))
        assert again.status_code == 409
        assert api_client.get("/api/v1/auth/bootstrap-status").json()["needs_setup"] is False
    finally:
        with SessionLocal() as db:
            user = db.query(User).filter(User.email == email).first()
            if user is not None:
                workspace_ids = [
                    row[0]
                    for row in db.query(WorkspaceMember.workspace_id).filter(
                        WorkspaceMember.user_id == user.id
                    )
                ]
                db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user.id).delete()
                db.query(Workspace).filter(Workspace.id.in_(workspace_ids)).delete()
                db.delete(user)
                db.commit()
