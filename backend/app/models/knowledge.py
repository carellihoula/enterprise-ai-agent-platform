"""Relational models for agent knowledge bases (multimodal RAG).

A knowledge base belongs to one workspace and, optionally, one agent. Documents uploaded to it
are chunked and embedded into a per-dimension vector table (``knowledge_chunks_768`` or
``knowledge_chunks_1024``) so that every table has a fixed vector size and its own HNSW index.
The chunk tables follow the column layout expected by LangChain's ``PGVectorStore`` while
remaining owned by Alembic. Chunk bookkeeping for LangChain's indexing API lives in
``knowledge_index_records`` and page descriptions produced by vision models are cached in
``knowledge_vision_cache`` so the same page is never described twice.
"""

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from sqlalchemy.sql.compiler import SQLCompiler
from sqlalchemy.sql.functions import FunctionElement

from app.core.database import Base
from app.models.entities import current_utc_time, generate_uuid

# [Portability] JSONB and TSVECTOR are Postgres-only; unit tests run the same models on SQLite
_METADATA_JSON = JSONB().with_variant(JSON(), "sqlite")
_TSVECTOR = TSVECTOR().with_variant(Text(), "sqlite")

SUPPORTED_EMBEDDING_DIMENSIONS: tuple[int, ...] = (768, 1024)


class _FrenchContentTsvector(FunctionElement[Any]):
    """Generated-column expression for the French full-text vector of ``content``."""

    inherit_cache = True
    name = "french_content_tsvector"


@compiles(_FrenchContentTsvector)
def _compile_tsvector_fallback(
    element: _FrenchContentTsvector, compiler: SQLCompiler, **kw: Any
) -> str:
    """Compiles the expression for non-Postgres dialects used in unit tests.

    Args:
        element (_FrenchContentTsvector): Expression being compiled.
        compiler (SQLCompiler): Active SQL compiler.
        **kw (Any): Compiler options.

    Returns:
        str: SQL copying the raw content, since ``to_tsvector`` only exists in Postgres.
    """
    return "content"


@compiles(_FrenchContentTsvector, "postgresql")
def _compile_tsvector_postgres(
    element: _FrenchContentTsvector, compiler: SQLCompiler, **kw: Any
) -> str:
    """Compiles the expression for Postgres.

    Args:
        element (_FrenchContentTsvector): Expression being compiled.
        compiler (SQLCompiler): Active SQL compiler.
        **kw (Any): Compiler options.

    Returns:
        str: French full-text vector of the chunk content.
    """
    return "to_tsvector('french', content)"


class KnowledgeVisionConfig(Base):
    """The vision model a workspace uses to describe charts and scanned PDF pages.

    One row per workspace; no row means vision is off and documents are indexed as text only.

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning workspace UUID (unique).
        provider_id (str): Chat provider id (``openai``, ``anthropic``, ``gemini``, ``custom``...).
        model (str): Vision-capable model identifier.
        provider_config_id (str | None): Models configuration whose key is reused, if any.
        api_key_encrypted (str | None): Own encrypted key when not reusing Models.
        base_url (str | None): Own endpoint URL for custom providers.
        updated_by (str | None): Last editor user UUID.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last modification timestamp.
    """

    __tablename__ = "knowledge_vision_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    provider_id: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(160), nullable=False)
    provider_config_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("workspace_provider_configs.id", ondelete="SET NULL"),
        nullable=True,
    )
    api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )


class KnowledgeBase(Base):
    """The searchable documents of one agent (one knowledge base per agent).

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning workspace (tenant) UUID.
        agent_id (str | None): Agent that searches this base; unique.
        name (str): Display name.
        description (str | None): Optional description shown to builders.
        embedding_provider_config_id (str | None): Models configuration whose key serves the
            embedding model; None when that configuration was removed.
        embedding_provider (str): Embedding family of that configuration.
        embedding_model (str): Embedding model identifier used to index and search.
        embedding_dim (int): Vector dimension; selects the chunk table used for storage.
        vision_enabled (bool): Whether visual PDF pages are described by the workspace
            vision model for this agent.
        created_by (str | None): Creator user UUID.
        created_at (datetime): Creation timestamp.
        updated_at (datetime): Last modification timestamp.
    """

    __tablename__ = "knowledge_bases"
    __table_args__ = (UniqueConstraint("agent_id", name="uq_knowledge_bases_agent"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    embedding_provider_config_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey(
            "workspace_provider_configs.id",
            ondelete="SET NULL",
            name="knowledge_bases_embedding_provider_config_id_fkey",
        ),
        nullable=True,
        index=True,
    )
    embedding_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(160), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    vision_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )


class KnowledgeDocument(Base):
    """A file uploaded to a knowledge base and its ingestion state.

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning workspace UUID, duplicated for tenant-scoped queries.
        knowledge_base_id (str): Parent knowledge base UUID.
        filename (str): Sanitized original filename.
        file_type (str): Normalized type key (``pdf``, ``markdown``, ``odt``, ``csv``, ``xlsx``).
        mime_type (str): MIME type recorded at upload.
        size_bytes (int): Original file size.
        content_sha256 (str): SHA-256 of the raw bytes, used for de-duplication and caching.
        storage_key (str): Object storage key of the original file (kept for page re-rendering).
        status (str): ``pending``, ``processing``, ``ready`` or ``failed``.
        error_message (str | None): Human-readable failure reason.
        chunk_count (int): Number of chunks currently indexed.
        visual_pages (list[dict[str, Any]]): Pages flagged as visual with their triggered signals.
        doc_metadata (dict[str, Any]): Extra document metadata (e.g. Markdown front matter).
        created_by (str | None): Uploader user UUID.
        created_at (datetime): Upload timestamp.
        updated_at (datetime): Last status change timestamp.
        processed_at (datetime | None): Completion timestamp of the last successful ingestion.
    """

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        UniqueConstraint(
            "knowledge_base_id", "content_sha256", name="uq_knowledge_documents_kb_sha256"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    knowledge_base_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending", index=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    visual_pages: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    doc_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=current_utc_time, onupdate=current_utc_time
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class _KnowledgeChunkColumns:
    """Column layout shared by every per-dimension chunk table.

    The names match what LangChain's ``PGVectorStore`` expects: ``langchain_id`` as the id
    column, ``content`` as page content, ``embedding`` as the vector, ``langchain_metadata`` as
    the JSON metadata column, and real columns for the tenant filters so that search predicates
    use B-tree indexes instead of JSON lookups.
    """

    langchain_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    knowledge_base_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False, default="text")
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # [Hybrid Search] French full-text vector maintained by Postgres so keyword search never drifts
    content_tsv: Mapped[str | None] = mapped_column(
        _TSVECTOR, Computed(_FrenchContentTsvector(), persisted=True), nullable=True
    )
    langchain_metadata: Mapped[dict[str, Any]] = mapped_column(
        _METADATA_JSON, nullable=False, default=dict
    )

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Index, ...]:  # noqa: N805
        """Builds the HNSW and full-text indexes for the concrete chunk table.

        Returns:
            tuple[Index, ...]: Index definitions bound to the concrete table name.
        """
        table = cls.__tablename__  # type: ignore[attr-defined]
        return (
            Index(
                f"ix_{table}_embedding_hnsw",
                "embedding",
                postgresql_using="hnsw",
                postgresql_with={"m": 16, "ef_construction": 64},
                postgresql_ops={"embedding": "vector_cosine_ops"},
            ),
            Index(f"ix_{table}_content_tsv", "content_tsv", postgresql_using="gin"),
        )


class KnowledgeChunk768(_KnowledgeChunkColumns, Base):
    """Chunks embedded with 768-dimension models (Gemini with reduced output size)."""

    __tablename__ = "knowledge_chunks_768"

    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)


class KnowledgeChunk1024(_KnowledgeChunkColumns, Base):
    """Chunks embedded with 1024-dimension models (bge-m3 through Ollama)."""

    __tablename__ = "knowledge_chunks_1024"

    embedding: Mapped[list[float]] = mapped_column(Vector(1024), nullable=False)


CHUNK_TABLE_BY_DIMENSION: dict[int, type[_KnowledgeChunkColumns]] = {
    768: KnowledgeChunk768,
    1024: KnowledgeChunk1024,
}


class KnowledgeIndexRecord(Base):
    """Record-manager rows used by LangChain's indexing API to skip unchanged chunks.

    Attributes:
        id (int): Surrogate primary key.
        namespace (str): Index namespace, one per knowledge base.
        key (str): Chunk hash key written to the vector store as its id.
        group_id (str | None): Source document UUID, used for incremental cleanup.
        updated_at (float): Server timestamp (seconds) of the last upsert.
    """

    __tablename__ = "knowledge_index_records"
    __table_args__ = (
        UniqueConstraint("namespace", "key", name="uq_knowledge_index_records_namespace_key"),
        Index("ix_knowledge_index_records_namespace_group", "namespace", "group_id"),
        Index("ix_knowledge_index_records_namespace_updated", "namespace", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    namespace: Mapped[str] = mapped_column(String(120), nullable=False)
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    group_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)


class KnowledgeVisionCache(Base):
    """Cached description of one visual page, keyed by file hash, page and vision model.

    Attributes:
        id (str): Primary key UUID string identifier.
        content_sha256 (str): SHA-256 of the source file.
        page_number (int): 1-based page number.
        vision_model (str): ``provider/model`` key of the model that produced the description.
        description (str): Description or transcription returned by the model.
        created_at (datetime): Creation timestamp.
    """

    __tablename__ = "knowledge_vision_cache"
    __table_args__ = (
        UniqueConstraint(
            "content_sha256",
            "page_number",
            "vision_model",
            name="uq_knowledge_vision_cache_page_model",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    vision_model: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)


class KnowledgeTable(Base):
    """A spreadsheet table loaded into its own SQL table for exact calculations.

    Attributes:
        id (str): Primary key UUID string identifier.
        workspace_id (str): Owning workspace UUID.
        knowledge_base_id (str): Parent knowledge base UUID.
        document_id (str): Source document UUID.
        sheet_name (str): Sheet the table comes from (file stem for CSV).
        table_index (int): Position of the table in its sheet.
        title (str | None): Text found above the table header.
        schema_name (str): Postgres schema dedicated to the workspace.
        table_name (str): SQL table name inside that schema.
        columns (list[dict[str, Any]]): ``name`` (SQL), ``label`` (original header) and ``type``.
        row_count (int): Number of data rows loaded.
        created_at (datetime): Creation timestamp.
    """

    __tablename__ = "knowledge_tables"
    __table_args__ = (
        UniqueConstraint("schema_name", "table_name", name="uq_knowledge_tables_schema_table"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    knowledge_base_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sheet_name: Mapped[str] = mapped_column(String(255), nullable=False)
    table_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    schema_name: Mapped[str] = mapped_column(String(63), nullable=False)
    table_name: Mapped[str] = mapped_column(String(63), nullable=False)
    columns: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_utc_time)
