"""End-to-end knowledge indexing and tenant isolation against Postgres with pgvector.

These tests run the real ingestion pipeline (storage, parsing, LangChain indexing API, record
manager, ``PGVectorStore``) with deterministic fake embeddings instead of Gemini or Ollama.
They are skipped when the configured database is not a reachable Postgres with pgvector.
"""

import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, engine
from app.models.auth import User, Workspace
from app.models.knowledge import (
    KnowledgeBase,
    KnowledgeChunk768,
    KnowledgeDocument,
)
from app.services.knowledge import ingestion, search
from app.services.knowledge.embeddings import EmbeddingTarget, KnowledgeEmbeddings
from app.services.knowledge.record_manager import PostgresRecordManager, knowledge_namespace
from app.services.storage_service import get_storage_backend

pytestmark = pytest.mark.integration

MARKDOWN = (
    "# Refund policy\n\n"
    "Refunds are issued within 14 days when the order number is provided by the customer.\n\n"
    "## Exceptions\n\n"
    "Digital goods cannot be refunded once downloaded, except when the file is corrupted.\n"
)


def _postgres_with_pgvector() -> bool:
    """Checks that the configured database is Postgres with the pgvector extension.

    Returns:
        bool: True when the integration environment is available.
    """
    if engine.dialect.name != "postgresql":
        return False
    try:
        with engine.connect() as connection:
            return bool(
                connection.execute(
                    text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
            )
    except Exception:
        return False


def make_knowledge_base(db: Session, workspace_id: str, name: str) -> KnowledgeBase:
    """Creates a knowledge base indexed with a fake 768-dimension model.

    Embeddings are faked in these tests, so no Models configuration is attached.

    Args:
        db (Session): Database session (flushed, not committed).
        workspace_id (str): Workspace UUID.
        name (str): Knowledge base name.

    Returns:
        KnowledgeBase: The flushed knowledge base.
    """
    kb = KnowledgeBase(
        workspace_id=workspace_id,
        name=name,
        embedding_provider="ollama",
        embedding_model="fake",
        embedding_dim=768,
    )
    db.add(kb)
    db.flush()
    return kb


@pytest.fixture
def tenants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[dict[str, Any], None, None]:
    """Creates two workspaces, each with one knowledge base, and fakes the embeddings.

    Args:
        tmp_path (Path): Temporary directory for local file storage.
        monkeypatch (pytest.MonkeyPatch): Patching helper.

    Yields:
        dict[str, Any]: Workspace and knowledge base ids for tenants ``a`` and ``b``.
    """
    if not _postgres_with_pgvector():
        pytest.skip("Postgres with pgvector is not available")
    monkeypatch.setenv("CHAT_UPLOADS_DIR", str(tmp_path))
    target = EmbeddingTarget(provider="ollama", model="fake", dimension=768)
    fake = KnowledgeEmbeddings(DeterministicFakeEmbedding(size=768), target, batch_size=16)
    monkeypatch.setattr(ingestion, "resolve_embedding_target", lambda db, kb: target)
    monkeypatch.setattr(ingestion, "build_embeddings", lambda resolved: fake)
    monkeypatch.setattr(search, "resolve_embedding_target", lambda db, kb: target)
    monkeypatch.setattr(search, "build_embeddings", lambda resolved: fake)

    suffix = uuid.uuid4().hex[:10]
    db = SessionLocal()
    user = User(email=f"rag-{suffix}@example.com", full_name="RAG Test", auth_provider="local")
    db.add(user)
    db.flush()
    ids: dict[str, Any] = {"user_id": user.id}
    for tenant in ("a", "b"):
        workspace = Workspace(name=f"RAG {tenant}", slug=f"rag-{tenant}-{suffix}", owner_id=user.id)
        db.add(workspace)
        db.flush()
        kb = make_knowledge_base(db, workspace.id, f"KB {tenant}")
        ids[tenant] = {"workspace_id": workspace.id, "kb_id": kb.id}
    db.commit()
    db.close()
    yield ids

    db = SessionLocal()
    for tenant in ("a", "b"):
        PostgresRecordManager(knowledge_namespace(ids[tenant]["kb_id"])).delete_keys(
            PostgresRecordManager(knowledge_namespace(ids[tenant]["kb_id"])).list_keys()
        )
        db.query(Workspace).filter(Workspace.id == ids[tenant]["workspace_id"]).delete()
    db.query(User).filter(User.id == ids["user_id"]).delete()
    db.commit()
    db.close()


def _add_document(tenant: dict[str, str], filename: str, content: bytes) -> str:
    """Stores a file and creates its pending document row.

    Args:
        tenant (dict[str, str]): Workspace and knowledge base ids.
        filename (str): File name.
        content (bytes): File content.

    Returns:
        str: Document id.
    """
    db = SessionLocal()
    document = KnowledgeDocument(
        workspace_id=tenant["workspace_id"],
        knowledge_base_id=tenant["kb_id"],
        filename=filename,
        file_type="markdown",
        mime_type="text/markdown",
        size_bytes=len(content),
        content_sha256=uuid.uuid4().hex,
        storage_key=f"knowledge/{tenant['workspace_id']}/{tenant['kb_id']}/{filename}",
    )
    db.add(document)
    db.commit()
    get_storage_backend().put_bytes(document.storage_key, content, "text/markdown")
    document_id = document.id
    db.close()
    return document_id


def _chunk_count(document_id: str) -> int:
    """Counts the stored chunks of a document.

    Args:
        document_id (str): Document id.

    Returns:
        int: Number of chunk rows.
    """
    db = SessionLocal()
    try:
        return (
            db.query(KnowledgeChunk768).filter(KnowledgeChunk768.document_id == document_id).count()
        )
    finally:
        db.close()


@pytest.mark.asyncio
async def test_search_never_returns_another_workspace_chunks(tenants: dict[str, Any]) -> None:
    """Identical documents in two workspaces: each search only sees its own workspace."""
    a, b = tenants["a"], tenants["b"]
    doc_a = _add_document(a, "policy.md", MARKDOWN.encode())
    doc_b = _add_document(b, "policy.md", MARKDOWN.encode())
    await ingestion.ingest_document(doc_a)
    await ingestion.ingest_document(doc_b)

    db = SessionLocal()
    try:
        statuses = {
            row.id: row.status
            for row in db.query(KnowledgeDocument).filter(KnowledgeDocument.id.in_([doc_a, doc_b]))
        }
        assert statuses == {doc_a: "ready", doc_b: "ready"}
        exact_chunk = (
            db.query(KnowledgeChunk768.content)
            .filter(KnowledgeChunk768.document_id == doc_b)
            .first()
        )
        assert exact_chunk is not None
        # [Worst Case] The query is byte-identical to a chunk of workspace B
        hits = await search.search_knowledge(
            db, a["workspace_id"], [a["kb_id"], b["kb_id"]], exact_chunk[0], top_k=10
        )
    finally:
        db.close()

    assert hits
    assert {hit.knowledge_base_id for hit in hits} == {a["kb_id"]}
    assert all(hit.document_id == doc_a for hit in hits)
    assert hits[0].score == pytest.approx(1.0, abs=1e-6)
    assert hits[0].content.startswith("File: policy.md\nSection: Refund policy")


@pytest.mark.asyncio
async def test_reindexing_unchanged_document_writes_nothing_and_delete_cleans_up(
    tenants: dict[str, Any],
) -> None:
    """Re-ingesting the same file keeps the same chunks; deleting removes chunks and records."""
    a = tenants["a"]
    doc_id = _add_document(a, "policy.md", MARKDOWN.encode())
    await ingestion.ingest_document(doc_id)
    first_count = _chunk_count(doc_id)
    assert first_count > 0
    record_manager = PostgresRecordManager(knowledge_namespace(a["kb_id"]))
    first_keys = sorted(record_manager.list_keys(group_ids=[doc_id]))

    await ingestion.ingest_document(doc_id)
    assert _chunk_count(doc_id) == first_count
    assert sorted(record_manager.list_keys(group_ids=[doc_id])) == first_keys

    db = SessionLocal()
    kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == a["kb_id"]).one()
    await ingestion.remove_document_chunks(kb, doc_id)
    db.close()
    assert _chunk_count(doc_id) == 0
    assert record_manager.list_keys(group_ids=[doc_id]) == []
