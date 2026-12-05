"""Vision descriptions of visual PDF pages: cache, failure isolation and indexed chunks.

The vision model is replaced by a counting fake so no external service is called. The tests
need Postgres (description cache and vector tables) and are skipped without it.
"""

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pymupdf
import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.core.database import SessionLocal
from app.models.auth import User, Workspace
from app.models.knowledge import (
    KnowledgeBase,
    KnowledgeChunk768,
    KnowledgeDocument,
    KnowledgeVisionCache,
)
from app.services.knowledge import ingestion, vision
from app.services.knowledge.embeddings import EmbeddingTarget, KnowledgeEmbeddings
from app.services.knowledge.vision import (
    VisionTarget,
    describe_pages,
    drop_unused_vision_cache,
    purge_expired_vision_cache,
)
from app.services.storage_service import get_storage_backend
from tests.integration.test_knowledge_pgvector import _postgres_with_pgvector, make_knowledge_base

pytestmark = pytest.mark.integration

TARGET = VisionTarget(provider="gemini", model="fake-vision")


class CountingVisionModel(BaseChatModel):
    """Fake multimodal model that counts calls and can fail on chosen pages.

    Attributes:
        calls (int): Number of invocations.
        fail (bool): Whether every call raises a non-retryable error.
    """

    calls: int = 0
    fail: bool = False

    @property
    def _llm_type(self) -> str:
        """Identifies the fake model.

        Returns:
            str: Model type name.
        """
        return "counting-vision"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: Any = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Returns a fixed chart description, or raises when configured to fail.

        Args:
            messages (list[BaseMessage]): Prompt messages (checked for the page image).
            stop (Any): Unused stop sequences.
            run_manager (Any): Unused callback manager.
            **kwargs (Any): Unused options.

        Returns:
            ChatResult: One generation with a description.

        Raises:
            ValueError: When ``fail`` is set.
        """
        self.calls += 1
        if self.fail:
            raise ValueError("invalid image")
        content = messages[-1].content
        assert isinstance(content, list)
        image_block = content[1]
        assert isinstance(image_block, dict) and image_block["type"] == "image_url"
        text = "Bar chart of monthly sales: April reaches 140 units, the highest month."
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


def _chart_pdf() -> bytes:
    """Builds a two-page PDF whose second page holds a vector chart.

    Returns:
        bytes: PDF content.
    """
    document = pymupdf.open()
    first = document.new_page()
    first.insert_text((72, 110), "Sales report", fontsize=20)
    first.insert_text((72, 150), "Sales grew all year long in every region.", fontsize=11)
    chart = document.new_page()
    chart.insert_text((72, 110), "Monthly sales", fontsize=20)
    for bar in range(32):
        height = 30 + (bar * 29) % 200
        x = 90 + bar * 13
        chart.draw_rect(pymupdf.Rect(x, 600 - height, x + 9, 600), fill=(0.2, 0.4, 0.8))
    return bytes(document.tobytes())


def _create_workspaces(count: int) -> tuple[str, list[str]]:
    """Creates an owner and workspaces that own cached descriptions.

    Args:
        count (int): Number of workspaces.

    Returns:
        tuple[str, list[str]]: Owner user id and workspace ids.
    """
    suffix = uuid.uuid4().hex[:10]
    with SessionLocal() as db:
        user = User(email=f"vision-cache-{suffix}@example.com", auth_provider="local")
        db.add(user)
        db.flush()
        workspaces = [
            Workspace(name=f"Cache {index}", slug=f"cache-{suffix}-{index}", owner_id=user.id)
            for index in range(count)
        ]
        db.add_all(workspaces)
        db.commit()
        return user.id, [workspace.id for workspace in workspaces]


def _delete_workspaces(user_id: str, workspace_ids: list[str]) -> None:
    """Deletes test workspaces (their cache entries cascade) and their owner.

    Args:
        user_id (str): Owner user id.
        workspace_ids (list[str]): Workspace ids.
    """
    with SessionLocal() as db:
        db.query(Workspace).filter(Workspace.id.in_(workspace_ids)).delete()
        db.query(User).filter_by(id=user_id).delete()
        db.commit()


@pytest.fixture
def chart_pdf() -> Generator[tuple[bytes, str, list[str]], None, None]:
    """Provides the chart PDF, a unique cache key and two workspaces, cleaned afterwards.

    Yields:
        tuple[bytes, str, list[str]]: PDF bytes, SHA cache key and two workspace ids.
    """
    if not _postgres_with_pgvector():
        pytest.skip("Postgres with pgvector is not available")
    user_id, workspace_ids = _create_workspaces(2)
    yield _chart_pdf(), uuid.uuid4().hex, workspace_ids
    _delete_workspaces(user_id, workspace_ids)


@pytest.mark.asyncio
async def test_second_pass_on_same_pdf_makes_no_vision_call(
    chart_pdf: tuple[bytes, str, list[str]],
) -> None:
    """The second description of the same file and page is served from the cache."""
    raw, sha, (workspace_id, _) = chart_pdf
    pages = [{"page": 2, "signals": ["vector_graphics"], "skipped": False}]
    model = CountingVisionModel()

    first = await describe_pages(
        workspace_id, raw, sha, pages, {2: "Monthly sales"}, TARGET, model=model
    )
    second = await describe_pages(
        workspace_id, raw, sha, pages, {2: "Monthly sales"}, TARGET, model=model
    )

    assert model.calls == 1
    assert first[0].text and not first[0].cached
    assert second[0].cached and second[0].text == first[0].text


@pytest.mark.asyncio
async def test_failed_page_is_reported_without_raising(
    chart_pdf: tuple[bytes, str, list[str]],
) -> None:
    """A vision error on a page is returned as a result and nothing is cached."""
    raw, sha, (workspace_id, _) = chart_pdf
    pages = [{"page": 2, "signals": ["vector_graphics"], "skipped": False}]
    results = await describe_pages(
        workspace_id, raw, sha, pages, {}, TARGET, model=CountingVisionModel(fail=True)
    )
    assert results[0].text is None and "invalid image" in (results[0].error or "")
    with SessionLocal() as db:
        assert db.query(KnowledgeVisionCache).filter_by(content_sha256=sha).count() == 0


@pytest.mark.asyncio
async def test_cache_is_private_to_a_workspace_and_expires(
    chart_pdf: tuple[bytes, str, list[str]],
) -> None:
    """Workspaces never share descriptions; entries go with the last file or after the TTL."""
    raw, sha, (first_ws, second_ws) = chart_pdf
    pages = [{"page": 2, "signals": ["vector_graphics"], "skipped": False}]
    model = CountingVisionModel()

    await describe_pages(first_ws, raw, sha, pages, {}, TARGET, model=model)
    other = await describe_pages(second_ws, raw, sha, pages, {}, TARGET, model=model)
    assert model.calls == 2 and not other[0].cached

    with SessionLocal() as db:
        # [Last Copy] No document of the first workspace uses this file anymore
        assert drop_unused_vision_cache(db, first_ws, [sha]) == 1
        db.commit()
        db.query(KnowledgeVisionCache).filter_by(workspace_id=second_ws).update(
            {"last_used_at": datetime.now(UTC) - timedelta(days=400)}
        )
        db.commit()
    assert purge_expired_vision_cache() >= 1
    with SessionLocal() as db:
        assert db.query(KnowledgeVisionCache).filter_by(content_sha256=sha).count() == 0


@pytest.fixture
def vision_kb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[dict[str, Any], None, None]:
    """Creates a workspace with a vision-enabled knowledge base and fakes both models.

    Args:
        tmp_path (Path): Local storage directory.
        monkeypatch (pytest.MonkeyPatch): Patching helper.

    Yields:
        dict[str, Any]: Ids and the counting vision model.
    """
    if not _postgres_with_pgvector():
        pytest.skip("Postgres with pgvector is not available")
    monkeypatch.setenv("CHAT_UPLOADS_DIR", str(tmp_path))
    embedding_target = EmbeddingTarget(provider="ollama", model="fake", dimension=768)
    fake_embeddings = KnowledgeEmbeddings(
        DeterministicFakeEmbedding(size=768), embedding_target, 16
    )
    model = CountingVisionModel()
    monkeypatch.setattr(ingestion, "resolve_embedding_target", lambda db, kb: embedding_target)
    monkeypatch.setattr(ingestion, "build_embeddings", lambda resolved: fake_embeddings)
    monkeypatch.setattr(ingestion, "resolve_vision_target", lambda db, kb: TARGET)
    monkeypatch.setattr(vision, "build_vision_model", lambda target: model)

    suffix = uuid.uuid4().hex[:10]
    db = SessionLocal()
    user = User(email=f"vision-{suffix}@example.com", auth_provider="local")
    db.add(user)
    db.flush()
    workspace = Workspace(name="Vision", slug=f"vision-{suffix}", owner_id=user.id)
    db.add(workspace)
    db.flush()
    kb = make_knowledge_base(db, workspace.id, "Reports")
    db.commit()
    ids = {"workspace_id": workspace.id, "kb_id": kb.id, "user_id": user.id, "model": model}
    db.close()
    yield ids

    db = SessionLocal()
    ingestion.clear_knowledge_base_index(db, db.get(KnowledgeBase, ids["kb_id"]))  # type: ignore[arg-type]
    db.query(Workspace).filter_by(id=ids["workspace_id"]).delete()
    db.query(User).filter_by(id=ids["user_id"]).delete()
    db.commit()
    db.close()


@pytest.mark.asyncio
async def test_ingestion_indexes_visual_descriptions_and_reuses_cache(
    vision_kb: dict[str, Any],
) -> None:
    """A chart page yields a ``visual_description`` chunk; reindexing calls the model no more."""
    raw = _chart_pdf()
    db = SessionLocal()
    document = KnowledgeDocument(
        workspace_id=vision_kb["workspace_id"],
        knowledge_base_id=vision_kb["kb_id"],
        filename="sales.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size_bytes=len(raw),
        content_sha256=uuid.uuid4().hex,
        storage_key=f"knowledge/{vision_kb['workspace_id']}/sales.pdf",
    )
    db.add(document)
    db.commit()
    get_storage_backend().put_bytes(document.storage_key, raw, "application/pdf")
    document_id = document.id
    db.close()

    await ingestion.ingest_document(document_id)
    await ingestion.ingest_document(document_id)

    with SessionLocal() as db:
        stored = db.get(KnowledgeDocument, document_id)
        assert stored is not None and stored.status == "ready"
        assert stored.visual_pages[0]["page"] == 2
        assert stored.visual_pages[0]["vision"] == "cached"
        visual_chunks = (
            db.query(KnowledgeChunk768)
            .filter_by(document_id=document_id, chunk_type="visual_description")
            .all()
        )
    assert vision_kb["model"].calls == 1
    assert len(visual_chunks) == 1
    assert visual_chunks[0].page_number == 2
    assert visual_chunks[0].content.startswith("File: sales.pdf\nSection: Monthly sales\nPage: 2")
    assert "April reaches 140 units" in visual_chunks[0].content
