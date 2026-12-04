"""Credential resolution of knowledge models (embeddings and vision)."""

from collections.abc import Generator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core.security import encrypt_api_key
from app.models.auth import User, Workspace
from app.models.entities import WorkspaceProviderConfig
from app.services.knowledge.credentials import KnowledgeConfigError
from app.services.knowledge.embeddings import build_embedding_target, embedding_family
from app.services.knowledge.vision import build_vision_target


@pytest.fixture
def db() -> Generator[Session, None, None]:
    """Provides an in-memory database with two workspaces and provider configurations.

    Yields:
        Session: Database session.
    """
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    session.add(User(id="u1", email="owner@example.com", auth_provider="local"))
    for workspace_id in ("ws-a", "ws-b"):
        session.add(Workspace(id=workspace_id, name=workspace_id, slug=workspace_id, owner_id="u1"))
    session.add_all(
        [
            WorkspaceProviderConfig(
                id="openai-a",
                workspace_id="ws-a",
                provider_id="openai",
                api_key_encrypted=encrypt_api_key("sk-models-a"),
            ),
            WorkspaceProviderConfig(id="mistral-nokey", workspace_id="ws-a", provider_id="mistral"),
            WorkspaceProviderConfig(
                id="openai-b",
                workspace_id="ws-b",
                provider_id="openai",
                api_key_encrypted=encrypt_api_key("sk-models-b"),
            ),
        ]
    )
    session.commit()
    yield session
    session.close()


def test_models_key_is_reused(db: Session) -> None:
    """Reusing Models takes the key saved there."""
    target = build_embedding_target(
        db, "ws-a", "openai", "text-embedding-3-small", 0, "openai-a", None, None
    )
    assert target.api_key == "sk-models-a" and target.can_shorten_vectors


def test_own_key_is_used_when_not_reusing_models(db: Session) -> None:
    """A model with its own key uses it instead of the Models key."""
    target = build_embedding_target(
        db, "ws-a", "openai", "text-embedding-3-small", 0, None, encrypt_api_key("sk-own"), None
    )
    assert target.api_key == "sk-own"


def test_configuration_of_another_workspace_is_refused(db: Session) -> None:
    """A Models configuration from another workspace is never used."""
    with pytest.raises(KnowledgeConfigError, match="no longer exists"):
        build_embedding_target(db, "ws-a", "openai", "m", 0, "openai-b", None, None)


@pytest.mark.parametrize(
    ("provider", "config_id", "base_url", "message"),
    [
        ("anthropic", None, None, "does not offer embeddings"),
        ("mistral", "mistral-nokey", None, "No API key"),
        ("openai", None, None, "No API key"),
        ("custom", None, None, "needs a base URL"),
    ],
)
def test_invalid_embedding_choices_are_explained(
    db: Session, provider: str, config_id: str | None, base_url: str | None, message: str
) -> None:
    """Missing keys, URLs or embedding support get a clear message.

    Args:
        db (Session): Database session.
        provider (str): Provider requested.
        config_id (str | None): Models configuration reused, if any.
        base_url (str | None): Own endpoint, if any.
        message (str): Expected message fragment.
    """
    with pytest.raises(KnowledgeConfigError, match=message):
        build_embedding_target(db, "ws-a", provider, "some-model", 0, config_id, None, base_url)


def test_local_ollama_and_keyless_vision_rules(db: Session) -> None:
    """Ollama needs no key; a hosted vision provider never runs without the workspace key."""
    target = build_embedding_target(db, "ws-a", "ollama", "bge-m3", 0, None, None, None)
    assert target.base_url and target.api_key is None
    assert embedding_family("groq") is None and embedding_family("mistralai") == "mistral"
    with pytest.raises(KnowledgeConfigError, match="No API key"):
        build_vision_target(db, "ws-a", "anthropic", "claude-sonnet", None, None, None)
    vision = build_vision_target(db, "ws-a", "openai", "gpt-4o-mini", "openai-a", None, None)
    assert vision.api_key == "sk-models-a" and vision.cache_key == "openai/gpt-4o-mini"
