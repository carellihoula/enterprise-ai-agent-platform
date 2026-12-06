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
