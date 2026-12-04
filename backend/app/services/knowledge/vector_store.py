"""LangChain ``PGVectorStore`` bound to the Alembic-managed chunk tables.

Each embedding dimension has its own table (``knowledge_chunks_768``, ``knowledge_chunks_1024``)
with a fixed-size vector column and its own HNSW index, so every similarity query hits an index
built for exactly that dimension. Tenant columns (workspace, knowledge base, document) are real
columns declared as ``metadata_columns``: LangChain filters translate to plain indexed SQL
predicates, and every search is forced through ``tenant_filter``.
"""

import threading

from langchain_postgres import PGEngine, PGVectorStore

from app.core.config import get_settings
from app.models.knowledge import SUPPORTED_EMBEDDING_DIMENSIONS
from app.services.knowledge.embeddings import KnowledgeEmbeddings

CHUNK_METADATA_COLUMNS: list[str] = [
    "workspace_id",
    "knowledge_base_id",
    "document_id",
    "chunk_type",
    "page_number",
]

_engine: PGEngine | None = None
# [Loop Agnostic] A thread lock, because callers may run on different event loops
_engine_lock = threading.Lock()


def chunk_table_name(dimension: int) -> str:
    """Returns the chunk table that stores vectors of a given dimension.

    Args:
        dimension (int): Embedding dimension.

    Returns:
        str: Table name.

    Raises:
        ValueError: If the dimension has no table.
    """
    if dimension not in SUPPORTED_EMBEDDING_DIMENSIONS:
        raise ValueError(f"Unsupported embedding dimension {dimension}.")
    return f"knowledge_chunks_{dimension}"


async def get_pg_engine() -> PGEngine:
    """Returns the process-wide async engine used by LangChain's vector store.

    Returns:
        PGEngine: Shared engine with its own connection pool.
    """
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                url = get_settings().database_url.get_secret_value()
                # [Pool Health] Long-lived workers must survive Postgres restarts
                _engine = PGEngine.from_connection_string(url, pool_pre_ping=True)
    return _engine


async def get_vector_store(embeddings: KnowledgeEmbeddings) -> PGVectorStore:
    """Opens the vector store for the dimension of an embeddings model.

    Args:
        embeddings (KnowledgeEmbeddings): Embeddings of the knowledge base(s) to query or index.

    Returns:
        PGVectorStore: Store bound to the matching chunk table.
    """
    engine = await get_pg_engine()
    return await PGVectorStore.create(
        engine,
        embedding_service=embeddings,
        table_name=chunk_table_name(embeddings.target.dimension),
        content_column="content",
        embedding_column="embedding",
        id_column="langchain_id",
        metadata_json_column="langchain_metadata",
        metadata_columns=CHUNK_METADATA_COLUMNS,
    )


def tenant_filter(workspace_id: str, knowledge_base_ids: list[str]) -> dict[str, object]:
    """Builds the mandatory filter applied to every knowledge search or bulk delete.

    Args:
        workspace_id (str): Caller's workspace UUID.
        knowledge_base_ids (list[str]): Knowledge bases the caller may read.

    Returns:
        dict[str, object]: LangChain metadata filter on indexed tenant columns.
    """
    return {
        "$and": [
            {"workspace_id": {"$eq": workspace_id}},
            {"knowledge_base_id": {"$in": list(knowledge_base_ids)}},
        ]
    }
