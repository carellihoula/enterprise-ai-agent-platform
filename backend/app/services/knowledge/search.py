"""Tenant-scoped knowledge search and the ``search_knowledge`` agent tool.

A search always starts from the caller's workspace: knowledge base ids are re-checked against
the database before any vector query, and the vector query itself carries a mandatory
workspace and knowledge base filter. Knowledge bases indexed with different embedding models
are searched separately (each with its own query vector) and the results are merged by
similarity.
"""

import json
import logging
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.engine.tool_metadata import READ_ONLY
from app.models.entities import Agent
from app.models.knowledge import KnowledgeBase, KnowledgeDocument
from app.services.knowledge.embeddings import (
    EmbeddingTarget,
    build_embeddings,
    resolve_embedding_target,
)
from app.services.knowledge.table_tool import build_table_query_tool
from app.services.knowledge.vector_store import get_vector_store, tenant_filter

logger = logging.getLogger(__name__)

SEARCH_TOOL_NAME = "search_knowledge"


@dataclass
class KnowledgeHit:
    """One retrieved chunk with what is needed to cite it.

    Attributes:
        content (str): Chunk text, context header included.
        filename (str): Source file name.
        document_id (str): Source document UUID.
        knowledge_base_id (str): Knowledge base UUID.
        chunk_type (str): Chunk category.
        page_number (int | None): First page of the chunk, for paginated files.
        page_end (int | None): Last page when the chunk spans pages.
        sheet (str | None): Sheet name, for spreadsheets.
        score (float): Cosine similarity in ``[-1, 1]``; higher is closer.
    """

    content: str
    filename: str
    document_id: str
    knowledge_base_id: str
    chunk_type: str
    page_number: int | None
    page_end: int | None
    sheet: str | None
    score: float


def _authorized_knowledge_bases(
    db: Session, workspace_id: str, knowledge_base_ids: list[str]
) -> list[KnowledgeBase]:
    """Keeps only the requested knowledge bases that belong to the workspace.

    Args:
        db (Session): Database session.
        workspace_id (str): Caller's workspace UUID.
        knowledge_base_ids (list[str]): Requested knowledge base UUIDs.

    Returns:
        list[KnowledgeBase]: Knowledge bases the caller may search.
    """
    if not knowledge_base_ids:
        return []
    return (
        db.query(KnowledgeBase)
        .filter(
            KnowledgeBase.workspace_id == workspace_id,
            KnowledgeBase.id.in_(knowledge_base_ids),
        )
        .all()
    )


async def search_knowledge(
    db: Session,
    workspace_id: str,
    knowledge_base_ids: list[str],
    query: str,
    top_k: int | None = None,
) -> list[KnowledgeHit]:
    """Searches knowledge bases of one workspace and returns the closest chunks.

    Args:
        db (Session): Database session.
        workspace_id (str): Caller's workspace UUID; results never come from another workspace.
        knowledge_base_ids (list[str]): Knowledge bases to search.
        query (str): Natural-language question.
        top_k (int | None): Number of results; defaults to the configured value.

    Returns:
        list[KnowledgeHit]: Results sorted by decreasing similarity.
    """
    limit = top_k or get_settings().knowledge_search_top_k
    kbs = _authorized_knowledge_bases(db, workspace_id, knowledge_base_ids)
    if not kbs or not query.strip():
        return []

    groups: dict[tuple[Any, ...], tuple[EmbeddingTarget, list[str]]] = {}
    for kb in kbs:
        target = resolve_embedding_target(db, kb)
        entry = groups.setdefault(target.cache_key, (target, []))
        entry[1].append(kb.id)

    hits: list[KnowledgeHit] = []
    for target, kb_ids in groups.values():
        store = await get_vector_store(build_embeddings(target))
        results = await store.asimilarity_search_with_score(
            query, k=limit, filter=tenant_filter(workspace_id, kb_ids)
        )
        for document, distance in results:
            metadata = document.metadata
            # [Defense In Depth] Never surface a row outside the requested tenant scope
            if (
                metadata.get("workspace_id") != workspace_id
                or metadata.get("knowledge_base_id") not in kb_ids
            ):
                logger.error("[Knowledge] Dropped out-of-scope chunk %s", document.id)
                continue
            hits.append(
                KnowledgeHit(
                    content=document.page_content,
                    filename=str(metadata.get("filename", "")),
                    document_id=str(metadata.get("document_id", "")),
                    knowledge_base_id=str(metadata.get("knowledge_base_id", "")),
                    chunk_type=str(metadata.get("chunk_type", "text")),
                    page_number=metadata.get("page_number"),
                    page_end=metadata.get("page_end"),
                    sheet=metadata.get("sheet"),
                    score=1.0 - float(distance),
                )
            )
    hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[:limit]


def format_hits_for_agent(hits: list[KnowledgeHit]) -> str:
    """Renders search results for the model, with a citation line per result.

    Args:
        hits (list[KnowledgeHit]): Search results.

    Returns:
        str: Text block listing each source and its content.
    """
    if not hits:
        return "No relevant passage was found in the knowledge bases."
    sections: list[str] = []
    for index, hit in enumerate(hits, start=1):
        location = ""
        if hit.page_number is not None:
            location = (
                f", pages {hit.page_number}-{hit.page_end}"
                if hit.page_end and hit.page_end != hit.page_number
                else f", page {hit.page_number}"
            )
        elif hit.sheet:
            location = f", sheet {hit.sheet}"
        sections.append(
            f"[{index}] Source: {hit.filename}{location} ({hit.chunk_type}, "
            f"similarity {hit.score:.2f})\n{hit.content}"
        )
    return "\n\n---\n\n".join(sections)


def agent_knowledge_base_ids(db: Session, agent: Agent) -> list[str]:
    """Lists the knowledge bases of an agent that have at least one indexed document.

    Args:
        db (Session): Database session.
        agent (Agent): Agent ORM record.

    Returns:
        list[str]: Knowledge base UUIDs.
    """
    if not agent.workspace_id:
        return []
    rows = (
        db.query(KnowledgeBase.id)
        .join(KnowledgeDocument, KnowledgeDocument.knowledge_base_id == KnowledgeBase.id)
        .filter(
            KnowledgeBase.workspace_id == agent.workspace_id,
            KnowledgeBase.agent_id == agent.id,
            KnowledgeDocument.status == "ready",
        )
        .distinct()
        .all()
    )
    return [row[0] for row in rows]


class _SearchKnowledgeArgs(BaseModel):
    """Arguments of the ``search_knowledge`` tool."""

    query: str = Field(..., description="Self-contained search query in the documents' language")
    top_k: int | None = Field(
        default=None, ge=1, le=20, description="Number of passages to return (default 6)"
    )


def build_knowledge_tools(db: Session, agent: Agent | None) -> list[StructuredTool]:
    """Builds the knowledge tools of an agent that has indexed documents.

    Args:
        db (Session): Database session used to list the agent's knowledge bases.
        agent (Agent | None): Executing agent.

    Returns:
        list[StructuredTool]: ``search_knowledge``, plus ``query_tables`` when spreadsheets
        were loaded, or an empty list.
    """
    if agent is None or not agent.workspace_id:
        return []
    kb_ids = agent_knowledge_base_ids(db, agent)
    if not kb_ids:
        return []
    workspace_id = agent.workspace_id

    async def _run(query: str, top_k: int | None = None) -> str:
        """Runs a tenant-scoped search for the agent.

        Args:
            query (str): Search query.
            top_k (int | None): Number of passages.

        Returns:
            str: Formatted passages with citations, or an error payload.
        """
        session = SessionLocal()
        try:
            hits = await search_knowledge(session, workspace_id, kb_ids, query, top_k)
            return format_hits_for_agent(hits)
        except Exception as exc:
            logger.warning("[Knowledge] search_knowledge failed: %s", exc)
            return json.dumps({"error": f"Knowledge search failed: {exc}"})
        finally:
            session.close()

    tools = [
        StructuredTool.from_function(
            coroutine=_run,
            name=SEARCH_TOOL_NAME,
            description=(
                "Search the documents attached to this agent (PDF, Markdown, ODT, CSV, Excel). "
                "Use it whenever the answer may be in those documents. Returns passages with "
                "their file name and page or sheet; cite them in the answer, e.g. 'according "
                "to report.pdf, page 4'. For exact figures from spreadsheets, use query_tables."
            ),
            args_schema=_SearchKnowledgeArgs,
            metadata=dict(READ_ONLY),
        )
    ]
    table_tool = build_table_query_tool(db, workspace_id, kb_ids)
    if table_tool is not None:
        tools.append(table_tool)
    return tools
