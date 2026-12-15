"""Critical tests for the trace export to the company's own tool: tenant isolation and secrets."""

import base64
from collections.abc import Generator
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_auth_context
from app.core.database import SessionLocal
from app.main import app
from app.models.instance import InstanceSetting
from app.services.instance_settings import EXPORT_SECTION, ExportConfig, export_config
from app.services.observability.export import export_processor

EXPORT = "/api/v1/admin/instance/observability-export"
LANGFUSE = {
    "enabled": True,
    "tool": "langfuse",
    "endpoint": "https://langfuse.example.com/api/public/otel",
    "public_key": "pk-lf-1234",
    "secret_key": "sk-lf-secret-value-5678",
    "api_key": "",
    "headers": "",
    "include_content": True,
}


@pytest.fixture
def clean_export_section() -> Generator[None, None, None]:
    """Removes the saved export section for the test and restores it and the exporter after.

    Yields:
        None: Control to the test.
    """
    with SessionLocal() as db:
        row = db.get(InstanceSetting, EXPORT_SECTION)
        original = dict(row.value) if row is not None else None
        if row is not None:
            db.delete(row)
            db.commit()
    yield
    with SessionLocal() as db:
        row = db.get(InstanceSetting, EXPORT_SECTION)
        if row is not None:
            db.delete(row)
        if original is not None:
            db.add(InstanceSetting(key=EXPORT_SECTION, value=original))
        db.commit()
    # [No Leak] A test target must not stay active for later tests
    export_processor.apply(ExportConfig())


def test_export_does_not_exist_on_the_saas(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, clean_export_section: None
) -> None:
    """On the SaaS one target would receive every company's traces: 404, and nothing exported."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "saas")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "https://collector.example.com")
    monkeypatch.setenv("OTEL_EXPORT_CONTENT", "true")
    assert api_client.get(EXPORT).status_code == 404
    assert api_client.put(EXPORT, json=LANGFUSE).status_code == 404
    assert api_client.post(f"{EXPORT}/test").status_code == 404
    assert export_config().ready is False


def test_export_is_reserved_to_instance_admins(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A workspace owner who is not an instance administrator cannot read or change it."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "self_hosted")
    owner_ctx = app.dependency_overrides[get_auth_context]()
    app.dependency_overrides[get_auth_context] = lambda: replace(owner_ctx, is_superadmin=False)
    assert api_client.get(EXPORT).status_code == 403
    assert api_client.put(EXPORT, json=LANGFUSE).status_code == 403


def test_langfuse_keys_are_encrypted_masked_and_applied_live(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch, clean_export_section: None
) -> None:
    """Keys are stored encrypted, returned masked, kept on a masked echo, and switch the export."""
    monkeypatch.setenv("DEPLOYMENT_MODE", "self_hosted")
    saved = api_client.put(EXPORT, json=LANGFUSE)
    assert saved.status_code == 200, saved.text
    returned = saved.json()
    assert returned["secret_key"] != LANGFUSE["secret_key"]
    assert returned["source"] == "app"

    with SessionLocal() as db:
        stored = db.get(InstanceSetting, EXPORT_SECTION)
        assert stored is not None
        assert "sk-lf-secret-value-5678" not in str(stored.value)

    pair = base64.b64encode(b"pk-lf-1234:sk-lf-secret-value-5678").decode()
    assert export_config().headers == {"Authorization": f"Basic {pair}"}
    # [Live Reload] Saving switches this process's exporter without a restart
    assert export_processor.include_content is True

    # [Masked Echo] Saving again without retyping the secret keeps it
    resaved = api_client.put(EXPORT, json={**LANGFUSE, "secret_key": returned["secret_key"]})
    assert resaved.status_code == 200
    assert export_config().secret_key == "sk-lf-secret-value-5678"

    turned_off = api_client.put(EXPORT, json={**LANGFUSE, "enabled": False})
    assert turned_off.status_code == 200
    assert export_processor.include_content is False
