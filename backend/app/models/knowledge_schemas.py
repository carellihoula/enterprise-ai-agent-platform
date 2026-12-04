"""Pydantic request and response contracts for the knowledge (RAG) API."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CredentialSource = Literal["models", "own"]


class ModelCredentialsInput(BaseModel):
    """How a knowledge model gets its key: reuse Models, or its own key and endpoint.

    Attributes:
        credential_source (CredentialSource): ``models`` reuses a configuration from Models;
            ``own`` uses ``api_key`` and ``base_url`` given here.
        provider_config_id (str | None): Models configuration to reuse (``models`` only).
        api_key (str | None): Own API key (``own`` only); omitted on update keeps the current one.
        base_url (str | None): Own endpoint URL for custom providers or a remote Ollama.
    """

    model_config = ConfigDict(extra="forbid")

    credential_source: CredentialSource = "own"
    provider_config_id: str | None = None
    api_key: str | None = Field(default=None, max_length=500)
    base_url: str | None = Field(default=None, max_length=255)


class ModelCredentialsView(BaseModel):
    """Credentials summary of a knowledge model; keys are never returned.

    Attributes:
        credential_source (str): ``models`` or ``own``.
        provider_config_id (str | None): Reused Models configuration.
        provider_config_label (str | None): Display name of that configuration.
        has_own_key (bool): Whether an own key is stored.
        base_url (str | None): Own endpoint URL.
    """

    credential_source: str
    provider_config_id: str | None
    provider_config_label: str | None
    has_own_key: bool
    base_url: str | None


class VisionConfigInput(ModelCredentialsInput):
    """Sets the workspace vision model.

    Attributes:
        provider_id (str): Chat provider id (``openai``, ``anthropic``, ``gemini``, ``custom``...).
        model (str): Vision-capable model identifier.
    """

    provider_id: str = Field(..., min_length=1, max_length=50)
    model: str = Field(..., min_length=1, max_length=160)


class VisionConfigResponse(ModelCredentialsView):
    """The workspace vision model."""

    provider_id: str
    model: str
    updated_at: datetime


class KnowledgeBaseCreate(BaseModel):
    """Enables the knowledge base of an agent with an embedding model from Models.

    Attributes:
        agent_id (str): Agent that will search the documents.
        provider_config_id (str): Models configuration that lists the embedding model.
        embedding_model (str): Embedding model name in that configuration.
        vision_enabled (bool): Whether visual PDF pages are described for this agent.
    """

    model_config = ConfigDict(extra="forbid")

    agent_id: str
    provider_config_id: str
    embedding_model: str = Field(..., min_length=1, max_length=160)
    vision_enabled: bool = True


class KnowledgeBaseUpdate(BaseModel):
    """Changes the embedding model (full reindex) or the vision switch of a knowledge base.

    Attributes:
        provider_config_id (str | None): Models configuration of the new embedding model.
        embedding_model (str | None): New embedding model name.
        vision_enabled (bool | None): New vision switch.
    """

    model_config = ConfigDict(extra="forbid")

    provider_config_id: str | None = None
    embedding_model: str | None = Field(default=None, min_length=1, max_length=160)
    vision_enabled: bool | None = None


class KnowledgeBaseResponse(BaseModel):
    """Public representation of an agent's knowledge base with document counters."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str | None
    name: str
    embedding_provider_config_id: str | None
    embedding_provider: str
    embedding_model: str
    embedding_dim: int
    vision_enabled: bool
    vision_available: bool = False
    document_count: int = 0
    ready_count: int = 0
    failed_count: int = 0
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentResponse(BaseModel):
    """Public representation of an uploaded document and its indexing status."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    knowledge_base_id: str
    filename: str
    file_type: str
    size_bytes: int
    status: str
    error_message: str | None
    chunk_count: int
    visual_pages: list[dict[str, Any]]
    created_at: datetime
    processed_at: datetime | None


class KnowledgeUploadResponse(KnowledgeDocumentResponse):
    """Upload result; ``duplicate`` is True when the same file was already in the base."""

    duplicate: bool = False


class KnowledgeSearchRequest(BaseModel):
    """Test-retrieval query against one knowledge base."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)


class KnowledgeSearchHit(BaseModel):
    """One retrieved passage."""

    content: str
    filename: str
    document_id: str
    chunk_type: str
    page_number: int | None
    page_end: int | None
    sheet: str | None
    score: float


class KnowledgeSearchResponse(BaseModel):
    """Test-retrieval results."""

    hits: list[KnowledgeSearchHit]
