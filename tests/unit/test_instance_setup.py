"""Critical tests for the self-hosted first-run setup and database preparation."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import setup as setup_api
from app.core.database import SessionLocal
from app.models.auth import User, Workspace, WorkspaceMember
from app.services.instance import setup_code


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> None:
    """Starts each test with empty rate-limit counters (setup allows 5 attempts a minute)."""
    from app.core.rate_limit import limiter

    # [Isolation] Counters live in Redis and would carry over from earlier test runs
    limiter._storage.reset()


def _payload(email: str, code: str | None = None) -> dict[str, str]:
    """Builds a setup request, with the instance's setup code unless another is given."""
    return {
        "setup_code": setup_code() if code is None else code,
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
        # [Takeover] Reaching the address first is not enough: the installer's code is required
        stranger = api_client.post("/api/v1/auth/setup", json=_payload(email, "AAAA-BBBB-CCCC"))
        assert stranger.status_code == 403
        assert stranger.json()["error"]["code"] == "INVALID_SETUP_CODE"

        # [Typing] Case, spaces and dashes do not matter
        typed = setup_code().lower().replace("-", " ")
        created = api_client.post("/api/v1/auth/setup", json=_payload(email, typed))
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
