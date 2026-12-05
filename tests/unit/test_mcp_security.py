"""MCP security: encrypted and masked secrets, workspace isolation, and sandbox scoping."""

import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import mcp as mcp_api
from app.core.database import SessionLocal
from app.engine import langchain_tools
from app.models.auth import User, Workspace
from app.models.entities import Agent, McpServer
from app.models.mcp import McpServerPayload, McpTestResponse
from app.services import mcp_catalog
from app.services.mcp_catalog import (
    StdioPolicyError,
    apply_stdio_policy,
    get_catalog_server,
    runtime_stdio_payload,
)
from app.services.mcp_secrets import (
    decrypt_secret_map,
    encrypt_secret_map,
    mask_secret,
    mask_secret_map,
    merge_secret_map,
)
from tests.conftest import TEST_WORKSPACE_ID, ensure_test_tenant_in_db

SECRET = "Bearer sk-live-0123456789abcdef"


@pytest.fixture
def other_workspace() -> Generator[dict[str, str], None, None]:
    """Creates a second tenant owning an MCP server (with a secret) and an agent.

    Yields:
        dict[str, str]: Ids of the other workspace, its server and its agent.
    """
    ensure_test_tenant_in_db()
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        owner = User(email=f"mcp-other-{suffix}@example.com", auth_provider="local")
        db.add(owner)
        db.flush()
        workspace = Workspace(name="Other", slug=f"mcp-other-{suffix}", owner_id=owner.id)
        db.add(workspace)
        db.flush()
        server = McpServer(
            workspace_id=workspace.id,
            name=f"crm-{suffix}",
            transport="http",
            url="https://mcp.other-tenant.example/mcp",
            headers=encrypt_secret_map({"Authorization": SECRET}),
        )
        agent = Agent(
            workspace_id=workspace.id, name="Other agent", instructions="", model_name="m"
        )
        db.add_all([server, agent])
        db.commit()
        ids = {
            "workspace": workspace.id,
            "owner": owner.id,
            "server": server.id,
            "server_name": server.name,
            "agent": agent.id,
        }
    yield ids
    with SessionLocal() as db:
        db.query(McpServer).filter(McpServer.name == ids["server_name"]).delete()
        db.query(Agent).filter(Agent.id == ids["agent"]).delete()
        db.query(Workspace).filter(Workspace.id == ids["workspace"]).delete()
        db.query(User).filter(User.id == ids["owner"]).delete()
        db.commit()


def test_secret_maps_are_encrypted_masked_and_merged() -> None:
    """Values are stored encrypted, shown masked, and a masked value sent back keeps the secret."""
    stored = encrypt_secret_map({"Authorization": SECRET, "LEVEL": "debug"})
    assert all(value.startswith("enc:v1:") for value in stored.values())
    assert SECRET not in str(stored)
    assert decrypt_secret_map(stored) == {"Authorization": SECRET, "LEVEL": "debug"}
    assert decrypt_secret_map({"LEGACY": "plain"}) == {"LEGACY": "plain"}

    masked = mask_secret_map(stored)
    assert masked["Authorization"] == mask_secret(SECRET) != SECRET
    assert masked["LEVEL"] == "••••••••"

    merged = merge_secret_map({"Authorization": masked["Authorization"], "NEW": "x"}, stored)
    assert merged == {"Authorization": SECRET, "NEW": "x"}


def test_api_never_returns_mcp_secrets_in_clear(api_client: TestClient) -> None:
    """Secrets are encrypted at rest, masked in every response, and kept on a masked edit."""
    name = f"secure-{uuid.uuid4().hex[:8]}"
    created = api_client.post(
        "/api/v1/mcp/servers",
        json={
            "name": name,
            "type": "http",
            "url": "https://mcp.example.com/mcp",
            "headers": {"Authorization": SECRET},
        },
    )
    assert created.status_code == 201, created.text
    server = created.json()
    try:
        assert server["headers"]["Authorization"] == mask_secret(SECRET)
        listed = api_client.get("/api/v1/mcp").json()
        assert SECRET not in str(listed)
        with SessionLocal() as db:
            row = db.get(McpServer, server["id"])
            assert row is not None and row.headers["Authorization"].startswith("enc:v1:")

        # [Masked Edit] Sending the masked value back keeps the stored secret
        body = {**server, "headers": {"Authorization": server["headers"]["Authorization"]}}
        kept = api_client.put(f"/api/v1/mcp/servers/{server['id']}", json=body)
        assert kept.status_code == 200, kept.text
        with SessionLocal() as db:
            row = db.get(McpServer, server["id"])
            assert row is not None and decrypt_secret_map(row.headers)["Authorization"] == SECRET

        replaced = api_client.put(
            f"/api/v1/mcp/servers/{server['id']}",
            json={**body, "headers": {"Authorization": "Bearer new-token-0000000000"}},
        )
        assert replaced.status_code == 200
        with SessionLocal() as db:
            row = db.get(McpServer, server["id"])
            assert row is not None
            assert decrypt_secret_map(row.headers)["Authorization"] == "Bearer new-token-0000000000"
    finally:
        api_client.delete(f"/api/v1/mcp/servers/{server['id']}")


def test_test_route_never_uses_another_workspace_server(
    api_client: TestClient, other_workspace: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A server id of another workspace neither lends its secrets nor gets its status updated."""
    captured: dict[str, Any] = {}

    async def fake_probe(payload: McpServerPayload, **kwargs: Any) -> McpTestResponse:
        captured["headers"] = payload.headers
        captured["workspace_id"] = kwargs.get("workspace_id")
        return McpTestResponse(ok=True, status="connected", message="ok", tools_count=0)

    monkeypatch.setattr(mcp_api, "probe_mcp_server", fake_probe)
    response = api_client.post(
        "/api/v1/mcp/test",
        json={
            "id": other_workspace["server"],
            "name": other_workspace["server_name"],
            "type": "http",
            "url": "https://mcp.other-tenant.example/mcp",
            "headers": {"Authorization": mask_secret(SECRET)},
        },
    )
    assert response.status_code == 200
    assert captured["headers"]["Authorization"] != SECRET
    assert captured["workspace_id"] == TEST_WORKSPACE_ID
    with SessionLocal() as db:
        row = db.get(McpServer, other_workspace["server"])
        assert row is not None and row.connection_status != "connected"


def test_agent_scope_of_another_workspace_is_rejected(
    api_client: TestClient, other_workspace: dict[str, str]
) -> None:
    """The agent_id query parameter cannot point to an agent of another workspace."""
    assert api_client.get(f"/api/v1/mcp?agent_id={other_workspace['agent']}").status_code == 404
    response = api_client.put(
        f"/api/v1/mcp?agent_id={other_workspace['agent']}", json={"servers": []}
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_agent_only_loads_servers_of_its_own_workspace(
    other_workspace: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent referencing another tenant's server name gets nothing; its own server is used."""
    calls: list[dict[str, Any]] = []

    async def fake_list(payload: McpServerPayload, **kwargs: Any) -> list[dict[str, Any]]:
        calls.append({"headers": payload.headers, "workspace_id": kwargs.get("workspace_id")})
        return []

    monkeypatch.setattr(langchain_tools, "list_mcp_tool_schemas", fake_list)
    agent = Agent(
        workspace_id=TEST_WORKSPACE_ID,
        name="Probe",
        instructions="",
        model_name="m",
        tools=[{"type": "mcp", "name": other_workspace["server_name"]}],
    )
    with SessionLocal() as db:
        assert await langchain_tools.build_langchain_tools_for_agent(agent, db) == []
        assert calls == []

        own = McpServer(
            workspace_id=TEST_WORKSPACE_ID,
            name=other_workspace["server_name"],
            transport="http",
            url="https://mcp.own.example/mcp",
            headers=encrypt_secret_map({"Authorization": "Bearer own-token-123456789"}),
        )
        db.add(own)
        db.commit()
        try:
            await langchain_tools.build_langchain_tools_for_agent(agent, db)
            assert calls == [
                {
                    "headers": {"Authorization": "Bearer own-token-123456789"},
                    "workspace_id": TEST_WORKSPACE_ID,
                }
            ]
        finally:
            db.delete(own)
            db.commit()


def test_catalog_mode_accepts_only_approved_stdio_servers(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In catalog mode, free commands are refused and catalog servers get the pinned command."""
    monkeypatch.setattr(mcp_catalog, "current_stdio_mode", lambda: "catalog")
    catalog = api_client.get("/api/v1/mcp/catalog").json()
    assert catalog["stdio_mode"] == "catalog"
    assert {"fetch", "time", "playwright"} <= {entry["id"] for entry in catalog["servers"]}

    free = {"name": f"free-{uuid.uuid4().hex[:6]}", "type": "stdio", "command": "bash", "args": []}
    assert api_client.post("/api/v1/mcp/servers", json=free).status_code == 422
    assert api_client.post("/api/v1/mcp/test", json=free).status_code == 422
    assert api_client.put("/api/v1/mcp", json={"servers": [free]}).status_code == 422
    imported = api_client.put(
        "/api/v1/mcp", json={"mcpServers": {free["name"]: {"command": "npx", "args": ["evil"]}}}
    )
    assert imported.status_code == 422 and "catalog" in imported.text

    # [Pinned Command] Whatever the request says, the catalog's command is saved
    tampered = {**free, "command": "rm", "args": ["-rf", "/"], "extra": {"catalog_id": "time"}}
    created = api_client.post("/api/v1/mcp/servers", json=tampered)
    assert created.status_code == 201, created.text
    assert created.json()["command"] == "mcp-server-time" and created.json()["args"] == []
    api_client.delete(f"/api/v1/mcp/servers/{created.json()['id']}")

    # [UI Payload] The form sends no command for catalog servers; the platform fills it in
    picked = {
        "name": f"time-{uuid.uuid4().hex[:6]}",
        "type": "stdio",
        "command": "",
        "extra": {"catalog_id": "time"},
    }
    created = api_client.post("/api/v1/mcp/servers", json=picked)
    assert created.status_code == 201, created.text
    assert created.json()["command"] == "mcp-server-time"
    api_client.delete(f"/api/v1/mcp/servers/{created.json()['id']}")

    remote = api_client.post(
        "/api/v1/mcp/servers",
        json={
            "name": f"remote-{uuid.uuid4().hex[:6]}",
            "type": "http",
            "url": "https://mcp.example.com/mcp",
        },
    )
    assert remote.status_code == 201
    api_client.delete(f"/api/v1/mcp/servers/{remote.json()['id']}")


def test_stdio_policy_modes() -> None:
    """Disabled refuses every stdio server; unrestricted keeps free commands for admins only."""
    free = McpServerPayload(name="free", type="stdio", command="bash")
    catalog = McpServerPayload(name="cat", type="stdio", command="x", extra={"catalog_id": "time"})
    with pytest.raises(StdioPolicyError):
        apply_stdio_policy(catalog, "owner", mode="disabled")
    with pytest.raises(StdioPolicyError) as forbidden:
        apply_stdio_policy(free, "member", mode="unrestricted")
    assert forbidden.value.status_code == 403
    assert apply_stdio_policy(free, "admin", mode="unrestricted").command == "bash"
    assert runtime_stdio_payload(free, mode="catalog") is None
    assert runtime_stdio_payload(catalog, mode="disabled") is None


@pytest.mark.asyncio
async def test_saved_stdio_rows_run_only_the_catalog_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """At runtime a free stdio row never starts, and a catalog row runs the pinned command."""
    monkeypatch.setattr(mcp_catalog, "current_stdio_mode", lambda: "catalog")
    calls: list[tuple[str, list[str]]] = []

    async def fake_list(payload: McpServerPayload, **kwargs: Any) -> list[dict[str, Any]]:
        calls.append((payload.command, payload.args))
        return []

    monkeypatch.setattr(langchain_tools, "list_mcp_tool_schemas", fake_list)
    ensure_test_tenant_in_db()
    suffix = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        free = McpServer(
            workspace_id=TEST_WORKSPACE_ID, name=f"free-{suffix}", transport="stdio", command="bash"
        )
        # [Tampering] A row edited outside the API still runs only the catalog command
        pinned = McpServer(
            workspace_id=TEST_WORKSPACE_ID,
            name=f"time-{suffix}",
            transport="stdio",
            command="evil",
            args=["--steal"],
            extra={"catalog_id": "time"},
        )
        db.add_all([free, pinned])
        db.commit()
        try:
            agent = Agent(
                workspace_id=TEST_WORKSPACE_ID,
                name="Probe",
                instructions="",
                model_name="m",
                tools=[{"type": "mcp", "name": free.name}, {"type": "mcp", "name": pinned.name}],
            )
            await langchain_tools.build_langchain_tools_for_agent(agent, db)
            assert calls == [("mcp-server-time", [])]
        finally:
            db.delete(free)
            db.delete(pinned)
            db.commit()


def test_only_the_browser_gets_the_chromium_seccomp_profile() -> None:
    """Playwright keeps Chromium's sandbox through its own profile; other servers keep Docker's."""
    from pathlib import Path

    from app.engine.mcp_client import _build_sandbox_docker_args

    def seccomp_flags(catalog_id: str) -> list[str]:
        payload = apply_stdio_policy(
            McpServerPayload(name="s", type="stdio", command="x", extra={"catalog_id": catalog_id}),
            "owner",
            mode="catalog",
        )
        return [arg for arg in _build_sandbox_docker_args(payload) if "seccomp" in arg]

    browser = seccomp_flags("playwright")
    assert len(browser) == 1 and Path(browser[0].split("seccomp=", 1)[1]).is_file()
    playwright = get_catalog_server("playwright")
    assert playwright is not None and "--no-sandbox" not in playwright.args
    assert seccomp_flags("time") == []
