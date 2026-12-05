"""Embedding models declared in Models and their protection while agents use them."""

import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import models as models_api
from app.core.database import SessionLocal
from app.core.security import encrypt_api_key
from app.models.entities import Agent, WorkspaceProviderConfig
from app.models.knowledge import KnowledgeBase
from tests.conftest import TEST_WORKSPACE_ID, ensure_test_tenant_in_db
from tests.integration.test_knowledge_pgvector import _postgres_with_pgvector

pytestmark = pytest.mark.integration


@pytest.fixture
def provider_configs(monkeypatch: pytest.MonkeyPatch) -> Generator[dict[str, Any], None, None]:
    """Creates an OpenAI and an Anthropic configuration plus an agent in the test workspace.

    The real embedding call is replaced by a fixed 1024-dimension measurement.

    Args:
        monkeypatch (pytest.MonkeyPatch): Patching helper.

    Yields:
        dict[str, Any]: Configuration and agent ids.
    """
    if not _postgres_with_pgvector():
        pytest.skip("Postgres with pgvector is not available")
    monkeypatch.setattr(models_api, "measure_dimension", lambda target: 1024)
    # [Fresh Database] This fixture runs before api_client, so it creates the test workspace
    ensure_test_tenant_in_db()
    suffix = uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        openai = WorkspaceProviderConfig(
            workspace_id=TEST_WORKSPACE_ID,
            provider_id="custom",
            custom_name=f"embeddings-{suffix}",
            base_url="http://localhost:11434/v1",
            api_key_encrypted=encrypt_api_key("sk-test"),
        )
        anthropic = WorkspaceProviderConfig(
            workspace_id=TEST_WORKSPACE_ID,
            provider_id="anthropic",
            custom_name=f"claude-{suffix}",
            api_key_encrypted=encrypt_api_key("sk-ant-test"),
        )
        agent = Agent(
            workspace_id=TEST_WORKSPACE_ID,
            name=f"RAG agent {suffix}",
            instructions="",
            provider_id="openai",
            model_name="gpt-4o-mini",
        )
        db.add_all([openai, anthropic, agent])
        db.commit()
        ids = {"embedding": openai.id, "anthropic": anthropic.id, "agent": agent.id}
    yield ids
    with SessionLocal() as db:
        db.query(KnowledgeBase).filter_by(agent_id=ids["agent"]).delete()
        db.query(Agent).filter_by(id=ids["agent"]).delete()
        db.query(WorkspaceProviderConfig).filter(
            WorkspaceProviderConfig.id.in_([ids["embedding"], ids["anthropic"]])
        ).delete()
        db.commit()


def test_embedding_models_are_typed_and_protected(
    provider_configs: dict[str, Any], api_client: TestClient
) -> None:
    """Embedding models are saved with the provider, kept apart from chat models, and cannot
    vanish while agents use them."""
    # [Fixture Order] provider_configs comes first so the test is skipped without Postgres
    # before api_client queries tables that SQLite runs do not create
    config_id = provider_configs["embedding"]
    form = {
        "custom_name": f"gateway-{config_id[:6]}",
        "models": ["llama-3"],
        "base_url": "http://localhost:11434/v1",
    }
    saved = api_client.put(
        f"/api/v1/models/id/{config_id}", json={**form, "embedding_models": ["bge-m3"]}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["embedding_models"] == [{"name": "bge-m3", "dimension": 1024}]
    assert saved.json()["models"] == ["llama-3"]

    refused = api_client.put(
        "/api/v1/models/anthropic", json={"models": ["claude"], "embedding_models": ["x"]}
    )
    assert refused.status_code == 422

    base = api_client.post(
        "/api/v1/knowledge-bases",
        json={
            "agent_id": provider_configs["agent"],
            "provider_config_id": config_id,
            "embedding_model": "bge-m3",
        },
    )
    assert base.status_code == 201, base.text
    assert base.json()["embedding_dim"] == 1024
    second = api_client.post(
        "/api/v1/knowledge-bases",
        json={
            "agent_id": provider_configs["agent"],
            "provider_config_id": config_id,
            "embedding_model": "bge-m3",
        },
    )
    assert second.status_code == 409

    in_use = api_client.put(f"/api/v1/models/id/{config_id}", json={**form, "embedding_models": []})
    assert in_use.status_code == 409
    assert api_client.delete(f"/api/v1/models/id/{config_id}").status_code == 409
