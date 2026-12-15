"""Critical tests for SCIM provisioning: protocol compliance and directory offboarding."""

import uuid
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from scim2_client.engines.httpx2 import SyncSCIMClient
from scim2_tester import check_server

from app.core.auth import create_access_token, generate_api_key
from app.core.cache import auth_cache
from app.core.database import SessionLocal
from app.main import app
from app.models.auth import ApiKey, AuditLog, RefreshToken, User, Workspace, WorkspaceMember
from app.models.instance import InstanceSetting
from app.services import scim_users
from app.services.scim_tokens import SCIM_SECTION, create_scim_token
from tests.conftest import ensure_test_tenant_in_db

SCIM = "/api/v1/scim/v2"
PATCH_OP = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
CORE_USER = "urn:ietf:params:scim:schemas:core:2.0:User"
ENTERPRISE_USER = "urn:ietf:params:scim:schemas:extension:enterprise:2.0:User"


@dataclass
class Directory:
    """A directory connected to the instance for one test.

    Attributes:
        client (TestClient): Client sending the SCIM token.
        workspace_id (str): Organization the provisioned people join.
    """

    client: TestClient
    workspace_id: str


class _CompleteEmails(TestClient):
    """Test client that gives an address to emails sent without one.

    scim2-tester fills only required sub-attributes, so it sends ``{"primary": true}``
    emails; no directory does, and the platform rightly refuses an account it cannot sign in.
    """

    def request(self, method: str, url: Any, **kwargs: Any) -> Any:
        """Completes email values, then sends the request.

        Args:
            method (str): HTTP method.
            url (Any): Target URL.
            **kwargs (Any): Request options.

        Returns:
            Any: The response.
        """
        body = kwargs.get("json")
        if isinstance(body, dict) and isinstance(body.get("emails"), list):
            kwargs["json"] = {
                **body,
                "emails": [
                    e if e.get("value") else {**e, "value": f"{uuid.uuid4().hex}@example.com"}
                    for e in body["emails"]
                ],
            }
        return super().request(method, url, **kwargs)


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> Generator[Directory, None, None]:
    """Connects a directory with a fresh SCIM token, and removes what it provisioned afterwards.

    Args:
        monkeypatch (pytest.MonkeyPatch): Points provisioning at the test organization.

    Yields:
        Directory: The connected directory.
    """
    # [Mode] SCIM is self-hosted only and switched off by default; CI runs without a .env
    monkeypatch.setenv("DEPLOYMENT_MODE", "self_hosted")
    monkeypatch.setenv("SCIM_ENABLED", "true")
    ctx = ensure_test_tenant_in_db(SessionLocal)
    with SessionLocal() as db:
        before = {u for (u,) in db.query(User.id)}
        saved = db.get(InstanceSetting, SCIM_SECTION)
        original = dict(saved.value) if saved is not None else None
        organization = db.get(Workspace, ctx.workspace_id)
        assert organization is not None
        db.expunge(organization)
    monkeypatch.setattr(scim_users, "instance_organization", lambda db: db.merge(organization))
    token = create_scim_token(ctx.user_id)
    headers = {"Authorization": f"Bearer {token}"}
    yield Directory(TestClient(app, headers=headers), ctx.workspace_id)
    with SessionLocal() as db:
        created = [u for (u,) in db.query(User.id) if u not in before]
        db.query(AuditLog).filter(AuditLog.resource_id.in_(created)).delete()
        db.query(ApiKey).filter(ApiKey.user_id.in_(created)).delete()
        db.query(RefreshToken).filter(RefreshToken.user_id.in_(created)).delete()
        db.query(WorkspaceMember).filter(WorkspaceMember.user_id.in_(created)).delete()
        db.query(User).filter(User.id.in_(created)).delete()
        row = db.get(InstanceSetting, SCIM_SECTION)
        if row is not None and original is None:
            db.delete(row)
        elif row is not None and original is not None:
            row.value = original
        db.commit()


def test_scim_server_passes_the_scim2_tester_compliance_checks(directory: Directory) -> None:
    """Discovery, CRUD, filters, attribute projection and PATCH follow RFC 7643/7644."""
    http = _CompleteEmails(
        app,
        base_url=f"http://test{SCIM}",
        headers={"Authorization": directory.client.headers["Authorization"]},
    )
    client = SyncSCIMClient(http)
    client.discover()
    results = check_server(client, resource_types=["User"])
    failures = [
        f"{r.title}: {r.reason}"
        for r in results
        if str(r.status).rsplit(".", 1)[-1] not in ("SUCCESS", "SKIPPED")
        # [Accepted Deviation] Removing `active` keeps the account's state: an account is
        # always either active or deactivated
        and not (r.title == "check_remove_attribute" and "'active'" in (r.reason or ""))
    ]
    assert len(results) > 50
    assert failures == []


def test_scim_requires_the_directory_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the instance's SCIM token, the directory gets a SCIM 401."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "self_hosted")
    monkeypatch.setenv("SCIM_ENABLED", "true")
    response = TestClient(app).get(f"{SCIM}/Users", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401
    assert response.json()["schemas"] == ["urn:ietf:params:scim:api:messages:2.0:Error"]


def test_scim_is_off_on_the_saas(directory: Directory, monkeypatch: pytest.MonkeyPatch) -> None:
    """On the SaaS, even a valid token is refused: one directory must not reach other teams."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "saas")
    response = directory.client.get(f"{SCIM}/Users")
    assert response.status_code == 404
    assert response.json()["schemas"] == ["urn:ietf:params:scim:api:messages:2.0:Error"]


def test_scim_is_off_unless_enabled(directory: Directory, monkeypatch: pytest.MonkeyPatch) -> None:
    """While provisioning is on hold, even a valid token on a self-hosted install is refused."""
    monkeypatch.setenv("SCIM_ENABLED", "false")
    response = directory.client.get(f"{SCIM}/Users")
    assert response.status_code == 404
    assert response.json()["schemas"] == ["urn:ietf:params:scim:api:messages:2.0:Error"]


def _entra_user(email: str) -> dict[str, Any]:
    """Builds a user as Microsoft Entra ID provisions it.

    Args:
        email (str): Work email, used as userPrincipalName.

    Returns:
        dict[str, Any]: The SCIM payload.
    """
    return {
        "schemas": [CORE_USER, ENTERPRISE_USER],
        "externalId": f"entra-{uuid.uuid4().hex[:8]}",
        "userName": email,
        "active": True,
        "displayName": "Ana Lopez",
        "emails": [{"primary": True, "type": "work", "value": email}],
        "name": {"formatted": "Ana Lopez", "familyName": "Lopez", "givenName": "Ana"},
        "title": "Account manager",
        "phoneNumbers": [{"type": "work", "value": "+33 1 23 45 67 89"}],
        ENTERPRISE_USER: {"department": "Sales", "employeeNumber": "4021"},
    }


def test_entra_lifecycle_provisions_updates_and_offboards(directory: Directory) -> None:
    """Entra ID creates, finds, renames and disables a person; disabling cuts every access."""
    client = directory.client
    email = f"ana-{uuid.uuid4().hex[:8]}@acme-corp.com"
    created = client.post(f"{SCIM}/Users", json=_entra_user(email))
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    assert "title" not in created.json() and ENTERPRISE_USER not in created.json()

    # [Directory Lookup] Entra checks whether the person exists before creating them
    found = client.get(f"{SCIM}/Users", params={"filter": f'userName eq "{email.upper()}"'})
    assert found.json()["totalResults"] == 1
    assert client.post(f"{SCIM}/Users", json=_entra_user(email)).status_code == 409

    with SessionLocal() as db:
        account = db.get(User, user_id)
        assert account is not None and account.full_name == "Ana Lopez"
        assert account.auth_provider == "oidc" and account.email_verified
        member = (
            db.query(WorkspaceMember)
            .filter_by(workspace_id=directory.workspace_id, user_id=user_id)
            .one()
        )
        assert member.role == "member"
        raw_key, prefix, key_hash = generate_api_key()
        db.add(
            ApiKey(
                workspace_id=directory.workspace_id,
                user_id=user_id,
                name="ana key",
                key_prefix=prefix,
                key_hash=key_hash,
                scopes=[],
            )
        )
        db.commit()
        access = create_access_token(
            user_id, account.token_version, workspace_id=member.workspace_id
        )

    renamed = client.patch(
        f"{SCIM}/Users/{user_id}",
        json={
            "schemas": [PATCH_OP],
            "Operations": [
                {"op": "Replace", "path": "name.familyName", "value": "Lopez-Martin"},
                {"op": "Add", "path": f"{ENTERPRISE_USER}:department", "value": "Support"},
            ],
        },
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"]["familyName"] == "Lopez-Martin"

    platform = TestClient(app)
    as_session = {"Authorization": f"Bearer {access}", "X-Workspace-Id": directory.workspace_id}
    as_key = {"Authorization": f"Bearer {raw_key}", "X-Workspace-Id": directory.workspace_id}
    auth_cache.reset_memory_store()
    assert platform.get("/api/v1/agents", headers=as_session).status_code == 200

    # [Entra Quirk] Entra sends the boolean as the string "False"
    disabled = client.patch(
        f"{SCIM}/Users/{user_id}",
        json={
            "schemas": [PATCH_OP],
            "Operations": [{"op": "Replace", "path": "active", "value": "False"}],
        },
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["active"] is False
    assert platform.get("/api/v1/agents", headers=as_session).status_code == 401
    assert platform.get("/api/v1/agents", headers=as_key).status_code == 401
    with SessionLocal() as db:
        logged = db.query(AuditLog).filter_by(
            action="instance.user_deactivate", resource_id=user_id
        )
        assert logged.count() == 1


def test_okta_deactivation_and_delete_keep_the_account(directory: Directory) -> None:
    """Okta's path-less PATCH deactivates; DELETE hides the account but keeps it."""
    client = directory.client
    email = f"bo-{uuid.uuid4().hex[:8]}@acme-corp.com"
    created = client.post(
        f"{SCIM}/Users",
        json={
            "schemas": [CORE_USER],
            "userName": email,
            "name": {"givenName": "Bo", "familyName": "Chen"},
            "emails": [{"primary": True, "value": email, "type": "work"}],
            "active": True,
        },
    )
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]

    deactivated = client.patch(
        f"{SCIM}/Users/{user_id}",
        json={"schemas": [PATCH_OP], "Operations": [{"op": "replace", "value": {"active": False}}]},
    )
    assert deactivated.status_code == 200 and deactivated.json()["active"] is False
    reactivated = client.patch(
        f"{SCIM}/Users/{user_id}",
        json={"schemas": [PATCH_OP], "Operations": [{"op": "replace", "value": {"active": True}}]},
    )
    assert reactivated.json()["active"] is True

    assert client.delete(f"{SCIM}/Users/{user_id}").status_code == 204
    assert client.get(f"{SCIM}/Users/{user_id}").status_code == 404
    with SessionLocal() as db:
        kept = db.get(User, user_id)
        assert kept is not None and not kept.is_active

    # [Rehire] Provisioning the same person again restores the kept account
    again = client.post(
        f"{SCIM}/Users",
        json={
            "schemas": [CORE_USER],
            "userName": email,
            "emails": [{"primary": True, "value": email}],
            "active": True,
        },
    )
    assert again.status_code == 201 and again.json()["id"] == user_id
    assert again.json()["active"] is True


def test_directory_only_sees_the_organization(directory: Directory) -> None:
    """Accounts outside the organization are invisible and untouchable through SCIM."""
    client = directory.client
    email = f"outsider-{uuid.uuid4().hex[:8]}@elsewhere.com"
    with SessionLocal() as db:
        outsider = User(email=email, auth_provider="local", email_verified=True)
        db.add(outsider)
        db.commit()
        outsider_id = outsider.id

    found = client.get(f"{SCIM}/Users", params={"filter": f'userName eq "{email}"'})
    assert found.json()["totalResults"] == 0
    listed = client.get(f"{SCIM}/Users", params={"count": 200}).json()
    assert outsider_id not in {r["id"] for r in listed.get("Resources", [])}
    assert client.get(f"{SCIM}/Users/{outsider_id}").status_code == 404
    disable = {
        "schemas": [PATCH_OP],
        "Operations": [{"op": "replace", "path": "active", "value": False}],
    }
    assert client.patch(f"{SCIM}/Users/{outsider_id}", json=disable).status_code == 404
    assert client.delete(f"{SCIM}/Users/{outsider_id}").status_code == 404
    with SessionLocal() as db:
        untouched = db.get(User, outsider_id)
        assert untouched is not None and untouched.is_active
