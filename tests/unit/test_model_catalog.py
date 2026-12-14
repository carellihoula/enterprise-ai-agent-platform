"""Tests for the bundled model catalog: suggestions, lookups and the context budget."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.engine.short_term_memory import PROMPT_BUDGET_TOKENS, prompt_budget_for
from app.services import model_catalog
from app.services.model_catalog import CatalogModel


def test_catalog_suggests_models_and_finds_them_by_any_spelling(api_client: TestClient) -> None:
    """The API suggests a provider's models, and lookups accept the usual name variants."""
    listed = api_client.get("/api/v1/models/catalog", params={"provider_id": "openai"})
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["info"]["source"].startswith("https://github.com/BerriAI/litellm/blob/")
    names = [m["model"] for m in body["models"]]
    assert "gpt-4o" in names
    # [Relevance] Retired models never come before current ones
    flags = [m["deprecated"] for m in body["models"]]
    assert flags == sorted(flags)

    gpt = api_client.get(
        "/api/v1/models/catalog/model", params={"provider_id": "OpenAI", "model": "GPT-4o"}
    ).json()
    assert gpt["context_window"] and gpt["input"] and gpt["output"]
    # [Prefixes] Gemini names often carry "models/" or the provider prefix
    gemini = next(m.model for m in model_catalog.suggest_models("gemini"))
    for spelling in (gemini, f"models/{gemini}", f"gemini/{gemini}"):
        assert model_catalog.find_model("gemini", spelling) is not None
    unknown = api_client.get(
        "/api/v1/models/catalog/model", params={"provider_id": "custom", "model": "my-finetune"}
    )
    assert unknown.status_code == 404
    assert (
        api_client.get("/api/v1/models/catalog", params={"provider_id": "custom"}).json()["models"]
        == []
    )


def test_prompt_budget_follows_a_smaller_context_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """Older messages are summarized before a small model's window overflows."""
    small = CatalogModel(provider="groq", model="tiny", mode="chat", context_window=32000)
    monkeypatch.setattr(
        "app.engine.short_term_memory.find_model",
        lambda provider, model: small if model == "tiny" else None,
    )
    assert prompt_budget_for("groq", "tiny") == 32000
    assert prompt_budget_for("groq", "unknown-model") == PROMPT_BUDGET_TOKENS
    assert prompt_budget_for(None, None) == PROMPT_BUDGET_TOKENS
