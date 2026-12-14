"""Critical tests for instance administration: settings secrets, access control, SSO domains."""

import uuid
from collections.abc import Generator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import auth as auth_api
from app.core.auth import get_auth_context, hash_password
from app.core.cache import auth_cache
from app.core.database import SessionLocal
from app.main import app
from app.models.auth import User
from app.models.instance import InstanceSetting
from app.services.instance_settings import SSO_SECTION, SsoConfig, sso_config

ADMIN = "/api/v1/admin/instance"


@pytest.fixture
def clean_sso_section() -> Generator[None, None, None]:
    """Removes the saved SSO section for the test and puts the original one back afterwards.

    Yields:
        None: Control to the test.
    """
    with SessionLocal() as db:
        row = db.get(InstanceSetting, SSO_SECTION)
        original = dict(row.value) if row is not None else None
        if row is not None:
            db.delete(row)
            db.commit()
    yield
    with SessionLocal() as db:
        row = db.get(InstanceSetting, SSO_SECTION)
        if row is not None:
            db.delete(row)
        if original is not None:
            db.add(InstanceSetting(key=SSO_SECTION, value=original))
        db.commit()


def test_saved_sso_settings_override_env_and_keep_the_secret_encrypted(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, clean_sso_section: None
) -> None:
    """Secrets are stored encrypted, returned masked, kept on a masked echo, and beat .env."""
    monkeypatch.setenv("OIDC_ISSUER_URL", "https://env-provider.example.com")
    monkeypatch.setenv("OIDC_CLIENT_ID", "env-client")
    assert sso_config().source == "env"

    body = {
        "enabled": True,
        "issuer_url": "https://login.example.com/realms/acme/",
        "client_id": "app-client",
        "client_secret": "super-secret-value-123",
        "button_label": "Acme SSO",
        "allowed_domains": ["@Acme.com", "acme.com", " "],
    }
    saved = api_client.put(f"{ADMIN}/sso", json=body)
    assert saved.status_code == 200, saved.text
    returned = saved.json()
    assert returned["client_secret"] != body["client_secret"]
    assert returned["allowed_domains"] == ["acme.com"]

    with SessionLocal() as db:
        stored = db.get(InstanceSetting, SSO_SECTION)
        assert stored is not None
        assert "super-secret-value-123" not in str(stored.value)

    effective = sso_config()
    assert effective.source == "app"
    assert effective.issuer_url == "https://login.example.com/realms/acme"
    assert effective.client_secret == "super-secret-value-123"

    # [Masked Echo] Saving the form again without retyping the secret must keep it
    resaved = api_client.put(
        f"{ADMIN}/sso", json={**body, "client_secret": returned["client_secret"]}
    )
    assert resaved.status_code == 200
    assert sso_config().client_secret == "super-secret-value-123"


def test_instance_administration_is_reserved_to_instance_admins(api_client: TestClient) -> None:
    """A workspace owner who is not an instance administrator gets 403 everywhere."""
    owner_ctx = app.dependency_overrides[get_auth_context]()
    app.dependency_overrides[get_auth_context] = lambda: replace(owner_ctx, is_superadmin=False)
    calls = [
        ("get", "/status"),
        ("get", "/sso"),
        ("put", "/sso"),
        ("get", "/smtp"),
        ("post", "/smtp/test"),
        ("get", "/users"),
        ("post", f"/users/{owner_ctx.user_id}/password-reset-link"),
    ]
    for method, path in calls:
        response = getattr(api_client, method)(
            f"{ADMIN}{path}", **({"json": {}} if method == "put" else {})
        )
        assert response.status_code == 403, f"{method} {path}: {response.status_code}"


def test_reset_link_lets_the_person_choose_a_new_password_once(api_client: TestClient) -> None:
    """An administrator's reset link works without an email server, and only once."""
    email = f"reset-{uuid.uuid4().hex[:8]}@example.com"
    with SessionLocal() as db:
        user = User(
            email=email, password_hash=hash_password("Old-password-123"), auth_provider="local"
        )
        db.add(user)
        db.commit()
        user_id = user.id
    try:
        link = api_client.post(f"{ADMIN}/users/{user_id}/password-reset-link")
        assert link.status_code == 200, link.text
        token = link.json()["url"].split("reset_token=", 1)[1]

        payload = {"token": token, "new_password": "New-password-456"}
        assert api_client.post("/api/v1/auth/reset-password", json=payload).status_code == 200
        assert api_client.post("/api/v1/auth/reset-password", json=payload).status_code == 400
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.id == user_id).delete()
            db.commit()


class _FakeResponse:
    """Minimal httpx response returning a fixed JSON body."""

    def __init__(self, body: dict[str, Any]) -> None:
        self._body = body

    def json(self) -> dict[str, Any]:
        return self._body

    def raise_for_status(self) -> None:
        return None


class _FakeProvider:
    """Stands in for httpx.AsyncClient talking to an identity provider."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> "_FakeProvider":
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def get(self, url: str, **kwargs: Any) -> _FakeResponse:
        if url.endswith("openid-configuration"):
            return _FakeResponse(
                {"token_endpoint": "https://idp/token", "userinfo_endpoint": "https://idp/userinfo"}
            )
        return _FakeResponse({"email": "mallory@outsider.com", "sub": "mallory"})

    async def post(self, url: str, **kwargs: Any) -> _FakeResponse:
        return _FakeResponse({"access_token": "provider-token"})


def test_sso_refuses_accounts_outside_the_allowed_domains(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid provider account from another domain cannot sign in, nor get an account."""
    monkeypatch.setattr(
        auth_api,
        "sso_config",
        lambda: SsoConfig(
            enabled=True,
            issuer_url="https://idp",
            client_id="client",
            allowed_domains=("acme.com",),
            source="app",
        ),
    )
    monkeypatch.setattr(auth_api.httpx, "AsyncClient", _FakeProvider)
    state = uuid.uuid4().hex
    auth_cache.set_json(
        f"oidc_state:{state}", {"redirect_uri": "https://app/callback"}, ttl_seconds=60
    )

    response = api_client.get(
        "/api/v1/auth/oidc/callback", params={"code": "c", "state": state}, follow_redirects=False
    )
    assert response.status_code == 403
    with SessionLocal() as db:
        assert db.query(User).filter(User.email == "mallory@outsider.com").first() is None


def test_deactivating_an_account_cuts_every_way_in() -> None:
    """A deactivated person loses their session, refresh token, API keys and password sign-in."""
    from app.core.auth import create_access_token, generate_api_key, issue_refresh_token
    from app.models.auth import ApiKey, RefreshToken, WorkspaceMember
    from app.models.entities import Agent
    from tests.conftest import ensure_test_tenant_in_db

    admin_ctx = ensure_test_tenant_in_db(SessionLocal)
    ws_id = admin_ctx.workspace_id
    email = f"leaver-{uuid.uuid4().hex[:8]}@example.com"
    password = "Leaver-password-123"
    with SessionLocal() as db:
        user = User(
            email=email,
            password_hash=hash_password(password),
            auth_provider="local",
            email_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(WorkspaceMember(workspace_id=ws_id, user_id=user.id, role="member"))
        raw_key, prefix, key_hash = generate_api_key()
        db.add(
            ApiKey(
                workspace_id=ws_id,
                user_id=user.id,
                name="leaver key",
                key_prefix=prefix,
                key_hash=key_hash,
                scopes=[],
            )
        )
        raw_refresh, _ = issue_refresh_token(db=db, user_id=user.id)
        agent = Agent(
            workspace_id=ws_id,
            created_by=user.id,
            name=f"Leaver agent {email}",
            instructions="x",
            provider_id="openai",
            model_name="gpt-test",
        )
        db.add(agent)
        db.commit()
        user_id = user.id
        agent_id = agent.id
        access = create_access_token(user.id, user.token_version, workspace_id=ws_id)

    client = TestClient(app)
    as_session = {"Authorization": f"Bearer {access}", "X-Workspace-Id": ws_id}
    as_key = {"Authorization": f"Bearer {raw_key}", "X-Workspace-Id": ws_id}
    try:
        auth_cache.reset_memory_store()
        assert client.get("/api/v1/agents", headers=as_session).status_code == 200
        assert client.get("/api/v1/agents", headers=as_key).status_code == 200

        app.dependency_overrides[get_auth_context] = lambda: admin_ctx
        own = client.post(f"{ADMIN}/users/{admin_ctx.user_id}/deactivate")
        assert own.status_code == 400
        done = client.post(f"{ADMIN}/users/{user_id}/deactivate")
        app.dependency_overrides.pop(get_auth_context, None)
        assert done.status_code == 200, done.text
        body = done.json()
        assert body["user"]["is_active"] is False
        assert body["sessions_closed"] == 1 and body["api_keys_revoked"] == 1
        assert body["items_transferred"] == 1
        with SessionLocal() as db:
            # [Handover] The agent goes to the workspace's owner, not to a deactivated account
            handed = db.get(Agent, agent_id)
            assert handed is not None and handed.created_by != user_id
            successor = db.get(User, handed.created_by)
            assert successor is not None and successor.is_active

        # [No Grace Period] Cached permissions must not keep the account usable
        assert client.get("/api/v1/agents", headers=as_session).status_code == 401
        assert client.get("/api/v1/agents", headers=as_key).status_code == 401
        refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": raw_refresh})
        assert refreshed.status_code in (401, 403)
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == 403

        app.dependency_overrides[get_auth_context] = lambda: admin_ctx
        back = client.post(f"{ADMIN}/users/{user_id}/reactivate")
        app.dependency_overrides.pop(get_auth_context, None)
        assert back.status_code == 200 and back.json()["is_active"] is True
        # [Fresh Start] Reactivation does not bring old keys back
        assert client.get("/api/v1/agents", headers=as_key).status_code == 401
        assert (
            client.post(
                "/api/v1/auth/login", json={"email": email, "password": password}
            ).status_code
            == 200
        )
    finally:
        app.dependency_overrides.pop(get_auth_context, None)
        with SessionLocal() as db:
            db.query(Agent).filter(Agent.id == agent_id).delete()
            db.query(ApiKey).filter(ApiKey.user_id == user_id).delete()
            db.query(RefreshToken).filter(RefreshToken.user_id == user_id).delete()
            db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user_id).delete()
            db.query(User).filter(User.id == user_id).delete()
            db.commit()


def test_company_admins_are_the_organization_owners_and_admins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On self-hosted, the organization role grants Settings > Instance, at once and safely."""
    from app.core.auth import create_access_token, generate_api_key
    from app.models.auth import ApiKey, Workspace, WorkspaceMember
    from app.services import admin_rights

    sent: list[str] = []

    def capture(to_email: str, subject: str, text_body: str) -> bool:
        """Records who would be emailed instead of sending.

        Args:
            to_email (str): Recipient.
            subject (str): Subject.
            text_body (str): Body.

        Returns:
            bool: Always True, as if sent.
        """
        sent.append(to_email)
        return True

    monkeypatch.setattr(admin_rights, "send_email", capture)
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        boss, helper, witness = (
            User(email=f"{n}-{suffix}@example.com", auth_provider="local", email_verified=True)
            for n in ("boss", "helper", "witness")
        )
        db.add_all([boss, helper, witness])
        db.flush()
        org = Workspace(
            name=f"Org {suffix}", slug=f"org-{suffix}", plan_tier="self_hosted", owner_id=boss.id
        )
        db.add(org)
        db.flush()
        db.add_all(
            [
                WorkspaceMember(workspace_id=org.id, user_id=boss.id, role="owner"),
                WorkspaceMember(workspace_id=org.id, user_id=helper.id, role="member"),
                WorkspaceMember(workspace_id=org.id, user_id=witness.id, role="admin"),
            ]
        )
        raw_key, prefix, key_hash = generate_api_key()
        db.add(
            ApiKey(
                workspace_id=org.id,
                user_id=helper.id,
                name="helper key",
                key_prefix=prefix,
                key_hash=key_hash,
                scopes=[],
            )
        )
        db.commit()
        ids = {"boss": boss.id, "helper": helper.id, "witness": witness.id, "org": org.id}
        org_id = org.id
        boss_jwt = create_access_token(boss.id, boss.token_version, workspace_id=org.id)
        helper_jwt = create_access_token(helper.id, helper.token_version, workspace_id=org.id)
    monkeypatch.setattr(admin_rights, "instance_organization", lambda db: db.get(Workspace, org_id))

    client = TestClient(app)
    as_boss = {"Authorization": f"Bearer {boss_jwt}", "X-Workspace-Id": org_id}
    as_helper = {"Authorization": f"Bearer {helper_jwt}", "X-Workspace-Id": org_id}
    as_key = {"Authorization": f"Bearer {raw_key}", "X-Workspace-Id": org_id}
    members = f"/api/v1/workspaces/{org_id}/members"
    try:
        auth_cache.reset_memory_store()
        assert client.get(f"{ADMIN}/status", headers=as_boss).status_code == 200
        assert client.get("/api/v1/auth/me", headers=as_boss).json()["user"]["is_instance_admin"]
        assert client.get(f"{ADMIN}/status", headers=as_helper).status_code == 403
        # [Tenant Boundary] A company admin only sees and acts on the company's people
        listed = {u["id"] for u in client.get(f"{ADMIN}/users", headers=as_boss).json()}
        assert listed == {ids["boss"], ids["helper"], ids["witness"]}
        outsider = "00000000-0000-0000-0000-000000000001"
        assert (
            client.post(f"{ADMIN}/users/{outsider}/deactivate", headers=as_boss).status_code == 404
        )
        assert (
            client.post(
                f"{ADMIN}/users/{outsider}/password-reset-link", headers=as_boss
            ).status_code
            == 404
        )

        promoted = client.patch(
            f"{members}/{ids['helper']}", json={"role": "admin"}, headers=as_boss
        )
        assert promoted.status_code == 200, promoted.text
        # [No Grace Period] The new company admin gets the instance settings on the next request
        assert client.get(f"{ADMIN}/status", headers=as_helper).status_code == 200
        assert client.get("/api/v1/auth/me", headers=as_helper).json()["user"]["is_instance_admin"]
        assert sent == [f"witness-{suffix}@example.com"]
        # [Interactive Only] Their API key never reaches instance-wide settings
        assert client.get(f"{ADMIN}/status", headers=as_key).status_code == 403
        # [Hierarchy] An admin cannot demote the owner
        coup = client.patch(f"{members}/{ids['boss']}", json={"role": "member"}, headers=as_helper)
        assert coup.status_code == 403

        demoted = client.patch(
            f"{members}/{ids['helper']}", json={"role": "member"}, headers=as_boss
        )
        assert demoted.status_code == 200
        assert client.get(f"{ADMIN}/status", headers=as_helper).status_code == 403
        assert len(sent) == 2
    finally:
        from app.models.auth import AuditLog

        with SessionLocal() as db:
            db.query(ApiKey).filter(ApiKey.workspace_id == org_id).delete()
            db.query(AuditLog).filter(AuditLog.workspace_id == org_id).delete()
            db.query(WorkspaceMember).filter(WorkspaceMember.workspace_id == org_id).delete()
            db.query(Workspace).filter(Workspace.id == org_id).delete()
            db.query(User).filter(User.id.in_(list(ids.values())[:3])).delete()
            db.commit()


def test_deleting_an_account_keeps_the_company_work() -> None:
    """Deletion needs deactivation first, removes the personal workspace and hands over the
    shared agent and the shared workspace the person owned."""
    from app.models.auth import Workspace, WorkspaceMember
    from app.models.entities import Agent
    from tests.conftest import ensure_test_tenant_in_db

    admin_ctx = ensure_test_tenant_in_db(SessionLocal)
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        user = User(email=f"gone-{suffix}@example.com", auth_provider="local", email_verified=True)
        db.add(user)
        db.flush()
        personal = Workspace(name="Personal", slug=f"personal-{suffix}", owner_id=user.id)
        shared = Workspace(name="Team", slug=f"team-{suffix}", plan_tier="team", owner_id=user.id)
        db.add_all([personal, shared])
        db.flush()
        db.add_all(
            [
                WorkspaceMember(
                    workspace_id=admin_ctx.workspace_id, user_id=user.id, role="member"
                ),
                WorkspaceMember(workspace_id=personal.id, user_id=user.id, role="owner"),
                WorkspaceMember(workspace_id=shared.id, user_id=user.id, role="owner"),
                WorkspaceMember(workspace_id=shared.id, user_id=admin_ctx.user_id, role="admin"),
            ]
        )
        agent = Agent(
            workspace_id=admin_ctx.workspace_id,
            created_by=user.id,
            name=f"Shared agent {suffix}",
            instructions="x",
            provider_id="openai",
            model_name="gpt-test",
        )
        db.add(agent)
        db.commit()
        user_id, personal_id, shared_id, agent_id = user.id, personal.id, shared.id, agent.id

    client = TestClient(app)
    app.dependency_overrides[get_auth_context] = lambda: admin_ctx
    try:
        # [Two Steps] An active account cannot be deleted
        assert client.delete(f"{ADMIN}/users/{user_id}").status_code == 400
        assert client.delete(f"{ADMIN}/users/{admin_ctx.user_id}").status_code == 400
        assert client.post(f"{ADMIN}/users/{user_id}/deactivate").status_code == 200
        done = client.delete(f"{ADMIN}/users/{user_id}")
        assert done.status_code == 200, done.text
        body = done.json()
        assert body["workspaces_deleted"] == 1 and body["workspaces_transferred"] == 1
        with SessionLocal() as db:
            assert db.get(User, user_id) is None
            assert db.get(Workspace, personal_id) is None
            team = db.get(Workspace, shared_id)
            assert team is not None and team.owner_id == admin_ctx.user_id
            role = (
                db.query(WorkspaceMember.role)
                .filter_by(workspace_id=shared_id, user_id=admin_ctx.user_id)
                .scalar()
            )
            assert role == "owner"
            handed = db.get(Agent, agent_id)
            assert handed is not None and handed.created_by not in (None, user_id)
    finally:
        app.dependency_overrides.pop(get_auth_context, None)
        with SessionLocal() as db:
            db.query(Agent).filter(Agent.id == agent_id).delete()
            db.query(Workspace).filter(Workspace.id.in_([personal_id, shared_id])).delete()
            db.query(WorkspaceMember).filter(WorkspaceMember.user_id == user_id).delete()
            db.query(User).filter(User.id == user_id).delete()
            db.commit()
