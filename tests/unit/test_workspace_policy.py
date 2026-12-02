"""Tests for the personal workspace rule: no invitations and no groups for solo accounts."""

from collections.abc import Callable, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.auth import AuthContext, get_auth_context
from app.core.database import Base, get_db
from app.core.permissions import ALL_PERMISSIONS
from app.main import app
from app.models.auth import User, Workspace, WorkspaceMember

OWNER_ID = "eeeeeeee-0000-0000-0000-000000000001"
PERSONAL_WS = "eeeeeeee-0000-0000-0000-000000000002"
TEAM_WS = "eeeeeeee-0000-0000-0000-000000000003"


@pytest.fixture
def client_factory() -> Generator[Callable[[str], TestClient], None, None]:
    """Provides a factory building clients authenticated as owner of a given workspace.

    Yields:
        Callable[[str], TestClient]: Builds a client for a given workspace id.
    """
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = factory()
    db.add(User(id=OWNER_ID, email="solo@example.com", auth_provider="local"))
    for ws_id, tier in ((PERSONAL_WS, "personal"), (TEAM_WS, "team")):
        db.add(Workspace(id=ws_id, name=tier, slug=f"ws-{tier}", plan_tier=tier, owner_id=OWNER_ID))
        db.add(WorkspaceMember(workspace_id=ws_id, user_id=OWNER_ID, role="owner"))
    db.commit()
    db.close()

    def override_get_db() -> Generator[Session, None, None]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    def make(workspace_id: str) -> TestClient:
        ctx = AuthContext(
            user_id=OWNER_ID,
            email="solo@example.com",
            full_name=None,
            is_superadmin=False,
            workspace_id=workspace_id,
            workspace_name="WS",
            workspace_plan="team",
            role="owner",
            permissions=ALL_PERMISSIONS,
            auth_method="jwt",
        )
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_auth_context] = lambda: ctx
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


def test_personal_workspace_rejects_invitations_and_groups(
    client_factory: Callable[[str], TestClient],
) -> None:
    """Verifies solo workspaces cannot invite collaborators or create groups."""
    client = client_factory(PERSONAL_WS)
    invite = client.post(
        f"/api/v1/workspaces/{PERSONAL_WS}/invitations",
        json={"email": "colleague@example.com", "role": "member"},
    )
    assert invite.status_code == 400
    assert invite.json()["error"]["code"] == "PERSONAL_WORKSPACE"
    group = client.post(f"/api/v1/workspaces/{PERSONAL_WS}/groups", json={"name": "Team"})
    assert group.status_code == 400


def test_team_workspace_still_allows_groups(client_factory: Callable[[str], TestClient]) -> None:
    """Verifies team workspaces keep group management."""
    client = client_factory(TEAM_WS)
    group = client.post(f"/api/v1/workspaces/{TEAM_WS}/groups", json={"name": "Team"})
    assert group.status_code == 201
