"""Tests of what each workspace role may do, at the permission level and at the API boundary."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.auth import AuthContext, get_auth_context
from app.core.permissions import Permission, resolve_role_permissions
from app.main import app

P = Permission

# [Contract] One row per role: what it must be able to do, and what it must never do
ROLE_MATRIX: dict[str, tuple[set[Permission], set[Permission]]] = {
    "viewer": ({P.AGENTS_READ, P.SESSIONS_READ}, {P.CHAT_RUN, P.AGENTS_WRITE, P.MODELS_MANAGE}),
    "member": (
        {P.CHAT_RUN, P.SESSIONS_WRITE, P.ATTACHMENTS_WRITE, P.AGENTS_READ},
        {P.AGENTS_WRITE, P.MCP_MANAGE, P.MODELS_MANAGE, P.OBSERVABILITY_READ, P.MEMBERS_MANAGE},
    ),
    "builder": (
        {P.CHAT_RUN, P.AGENTS_WRITE, P.AGENTS_DELETE, P.OBSERVABILITY_READ, P.MCP_READ},
        {P.MCP_MANAGE, P.MODELS_MANAGE, P.MEMBERS_MANAGE, P.APIKEYS_MANAGE},
    ),
    "admin": (
        {P.AGENTS_WRITE, P.MCP_MANAGE, P.MODELS_MANAGE, P.MEMBERS_MANAGE, P.APIKEYS_MANAGE},
        set(),
    ),
    "owner": (set(Permission), set()),
}


@pytest.mark.parametrize("role", sorted(ROLE_MATRIX))
def test_role_permissions_match_the_matrix(role: str) -> None:
    """Each role holds the permissions its job needs and none of those reserved above it."""
    granted = resolve_role_permissions(role)
    allowed, denied = ROLE_MATRIX[role]
    assert {p.value for p in allowed} <= granted
    assert not ({p.value for p in denied} & granted)


def _client_as(role: str) -> TestClient:
    """Returns a client authenticated with the effective permissions of a role.

    Args:
        role (str): Workspace role.

    Returns:
        TestClient: Client whose auth dependency is overridden; the caller clears overrides.
    """
    ctx = AuthContext(
        user_id="user-1",
        email=f"{role}@example.com",
        full_name=None,
        is_superadmin=False,
        workspace_id="ws-1",
        workspace_name="Acme",
        workspace_plan="team",
        role=role,
        permissions=resolve_role_permissions(role),
        auth_method="jwt",
    )
    app.dependency_overrides[get_auth_context] = lambda: ctx
    return TestClient(app)


# [Admin Only] Routes that store provider keys, prices or MCP credentials
ADMIN_ONLY_ROUTES = [
    ("post", "/api/v1/models/custom"),
    ("post", "/api/v1/models/test"),
    ("put", "/api/v1/models/openai"),
    ("delete", "/api/v1/models/id/some-config"),
    ("put", "/api/v1/observability/prices"),
    ("delete", "/api/v1/observability/prices/some-price"),
    ("put", "/api/v1/mcp"),
    ("post", "/api/v1/mcp/servers"),
    ("delete", "/api/v1/mcp/servers/some-server"),
    ("post", "/api/v1/mcp/test"),
]


@pytest.mark.parametrize("role", ["member", "builder"])
@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY_ROUTES)
def test_model_and_mcp_configuration_is_admin_only(role: str, method: str, path: str) -> None:
    """Builders and members are refused before any model or MCP configuration is touched."""
    client = _client_as(role)
    try:
        response = (
            getattr(client, method)(path)
            if method == "delete"
            else getattr(client, method)(path, json={})
        )
        assert response.status_code == 403, (role, method, path, response.status_code)
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/api/v1/agents"), ("delete", "/api/v1/agents/some-agent")],
)
def test_members_cannot_build_agents(method: str, path: str) -> None:
    """A member uses the agents shared with them but cannot create or delete one."""
    client = _client_as("member")
    try:
        response = (
            getattr(client, method)(path)
            if method == "delete"
            else getattr(client, method)(path, json={})
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path"), [("post", "/api/v1/models/custom"), ("put", "/api/v1/mcp")]
)
def test_admins_pass_the_permission_check(method: str, path: str) -> None:
    """The 403s above come from the role: an admin gets past the check to body validation."""
    client = _client_as("admin")
    try:
        assert getattr(client, method)(path, json={"invalid": True}).status_code != 403
    finally:
        app.dependency_overrides.clear()
