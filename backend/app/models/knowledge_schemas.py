"""Pydantic request and response contracts for the knowledge (RAG) API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeBaseCreate(BaseModel):
    """Enables the knowledge base of an agent with an embedding model from Models.

    Attributes:
        agent_id (str): Agent that will search the documents.
        provider_config_id (str): Models configuration that lists the embedding model.
        embedding_model (str): Embedding model name in that configuration.
        vision_enabled (bool): Whether visual PDF pages are described for this agent.
        vision_provider_config_id (str | None): Models configuration of the vision model.
        vision_model (str | None): Chat model describing visual pages; None reuses the
            agent's chat model.
    """

    model_config = ConfigDict(extra="forbid")

    agent_id: str
    provider_config_id: str
    embedding_model: str = Field(..., min_length=1, max_length=160)
    vision_enabled: bool = True
    vision_provider_config_id: str | None = None
    vision_model: str | None = Field(default=None, min_length=1, max_length=160)


class KnowledgeBaseUpdate(BaseModel):
    """Changes the embedding model (full reindex) or the vision settings of a knowledge base.

    The vision model changes only when ``vision_model`` is sent; sending it as null switches
    back to the agent's chat model.

    Attributes:
        provider_config_id (str | None): Models configuration of the new embedding model.
        embedding_model (str | None): New embedding model name.
        vision_enabled (bool | None): New vision switch.
        vision_provider_config_id (str | None): Models configuration of the vision model.
        vision_model (str | None): Vision model name, or null for the agent's chat model.
    """

    model_config = ConfigDict(extra="forbid")

    provider_config_id: str | None = None
    embedding_model: str | None = Field(default=None, min_length=1, max_length=160)
    vision_enabled: bool | None = None
    vision_provider_config_id: str | None = None
    vision_model: str | None = Field(default=None, min_length=1, max_length=160)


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
    vision_provider_config_id: str | None
    vision_model: str | None
    document_count: int = 0
    ready_count: int = 0
    failed_count: int = 0
    created_at: datetime
    updated_at: datetime


class VisionCheckRequest(BaseModel):
    """A vision model to test before it is used for an agent.

    Attributes:
        agent_id (str): Agent whose chat model is tested when no model is given.
        provider_config_id (str | None): Models configuration of the model to test.
        model (str | None): Model to test; None tests the agent's chat model.
    """

    model_config = ConfigDict(extra="forbid")

    agent_id: str
    provider_config_id: str | None = None
    model: str | None = Field(default=None, min_length=1, max_length=160)


class VisionCheckResponse(BaseModel):
    """Result of a vision test.

    Attributes:
        model (str | None): Model that was tested, when it could be resolved.
        reads_images (bool): Whether the model read the code written in the test image.
        message (str | None): Why the test failed.
    """

    model: str | None
    reads_images: bool
    message: str | None = None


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
