"""Document ingestion: parse, chunk, embed and index, then track the document status.

Ingestion runs as an in-process background task, in the same way the chat endpoint already runs
its memory maintenance (``asyncio.create_task``). Documents left ``pending`` or ``processing``
by a restart are picked up again at startup, so no upload is silently lost. Indexing goes
through LangChain's indexing API with a Postgres record manager: re-ingesting an unchanged
document writes nothing, and a changed document has its stale chunks removed.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from langchain_core.documents import Document
from langchain_core.indexing import aindex
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.knowledge import (
    CHUNK_TABLE_BY_DIMENSION,
    KnowledgeBase,
    KnowledgeDocument,
    KnowledgeTable,
)
from app.services.knowledge.chunker import (
    ChunkDraft,
    ChunkingOptions,
    chunk_blocks,
    heading_paths_by_page,
    visual_description_chunks,
)
from app.services.knowledge.embeddings import (
    KnowledgeConfigError,
    build_embeddings,
    resolve_embedding_target,
)
from app.services.knowledge.markdown_parser import parse_markdown
from app.services.knowledge.odt_converter import odt_to_markdown
from app.services.knowledge.pdf_extractor import PdfPageText, extract_pdf
from app.services.knowledge.record_manager import PostgresRecordManager, knowledge_namespace
from app.services.knowledge.spreadsheet_reader import read_csv, read_excel
from app.services.knowledge.table_chunks import TableChunkOptions, row_chunks, schema_chunk
from app.services.knowledge.table_extractor import ExtractedTable, extract_tables
from app.services.knowledge.table_store import (
    create_sql_table,
    drop_sql_tables,
    ensure_workspace_schema,
    grant_reader,
    sql_column_names,
    sql_table_name,
    workspace_schema,
)
from app.services.knowledge.vector_store import get_vector_store
from app.services.knowledge.vision import (
    describe_pages,
    drop_unused_vision_cache,
    purge_expired_vision_cache,
    resolve_vision_target,
)
from app.services.knowledge.visual_detection import DetectionOptions
from app.services.observability.context import TelemetryContext, set_telemetry_context
from app.services.storage_service import get_storage_backend

logger = logging.getLogger(__name__)

FILE_TYPE_BY_EXTENSION: dict[str, str] = {
    ".pdf": "pdf",
    ".md": "markdown",
    ".markdown": "markdown",
    ".odt": "odt",
    ".csv": "csv",
    ".xlsx": "xlsx",
    ".xls": "xls",
}
MIME_BY_FILE_TYPE: dict[str, str] = {
    "pdf": "application/pdf",
    "markdown": "text/markdown",
    "odt": "application/vnd.oasis.opendocument.text",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
}
SPREADSHEET_TYPES: frozenset[str] = frozenset({"csv", "xlsx", "xls"})

# [Background Tasks] Strong references keep running tasks from being garbage-collected
_running_tasks: set[asyncio.Task[None]] = set()
_scheduled_ids: set[str] = set()
# [Throughput] Documents parsed and embedded at the same time per process
_DOCUMENT_CONCURRENCY = 2
_document_slots: asyncio.Semaphore | None = None


class DocumentProcessingError(Exception):
    """Raised with a user-readable message when a document cannot be indexed."""


@dataclass
class ParsedDocument:
    """Chunks and metadata extracted from one file.

    Attributes:
        chunks (list[ChunkDraft]): Chunks ready to embed.
        metadata (dict[str, Any]): Document-level metadata (front matter, page count, ...).
        visual_pages (list[dict[str, Any]]): Pages flagged as visual, with their signals.
        page_texts (dict[int, str]): Extracted text by page, sent along with page images.
        page_heading_paths (dict[int, list[str]]): Heading breadcrumb in force on each page.
        tables (list[ExtractedTable]): Spreadsheet tables, loaded into SQL during ingestion.
    """

    chunks: list[ChunkDraft]
    metadata: dict[str, Any] = field(default_factory=dict)
    visual_pages: list[dict[str, Any]] = field(default_factory=list)
    page_texts: dict[int, str] = field(default_factory=dict)
    page_heading_paths: dict[int, list[str]] = field(default_factory=dict)
    tables: list[ExtractedTable] = field(default_factory=list)


def chunking_options() -> ChunkingOptions:
    """Builds chunking options from application settings.

    Returns:
        ChunkingOptions: Current chunk size, overlap and merge threshold.
    """
    settings = get_settings()
    return ChunkingOptions(
        chunk_tokens=settings.knowledge_chunk_tokens,
        overlap_tokens=settings.knowledge_chunk_overlap_tokens,
        min_section_tokens=settings.knowledge_markdown_min_section_tokens,
    )


def detection_options() -> DetectionOptions:
    """Builds visual-page thresholds from application settings.

    Returns:
        DetectionOptions: Current detection thresholds.
    """
    settings = get_settings()
    return DetectionOptions(
        image_area_ratio=settings.knowledge_image_area_ratio,
        min_vector_paths=settings.knowledge_min_vector_paths,
        vector_area_ratio=settings.knowledge_vector_area_ratio,
        scanned_text_chars=settings.knowledge_scanned_text_chars,
    )


def select_visual_pages(filename: str, pages: list[PdfPageText]) -> list[dict[str, Any]]:
    """Keeps the visual pages of a PDF, capped per document, and logs the decision.

    Every detected page is recorded with its signals and metrics so thresholds can be tuned.
    Pages beyond the per-document cap are kept in the report but flagged as skipped.

    Args:
        filename (str): Source file name, for logs.
        pages (list[PdfPageText]): Per-page extraction results.

    Returns:
        list[dict[str, Any]]: One entry per visual page with ``page``, ``signals``,
        ``metrics`` and ``skipped``.
    """
    settings = get_settings()
    visual = [page.visual for page in pages if page.visual.is_visual]
    limit = settings.knowledge_max_visual_pages
    report: list[dict[str, Any]] = []
    for position, page_report in enumerate(visual):
        entry = page_report.to_dict()
        entry["skipped"] = position >= limit
        report.append(entry)
    if len(visual) > limit:
        logger.warning(
            "[Knowledge] %s has %s visual pages; only the first %s will be described",
            filename,
            len(visual),
            limit,
        )
    if settings.knowledge_detection_dry_run:
        # [Calibration] Dry run reports what would be sent to the vision model, and nothing more
        for entry in report:
            logger.info(
                "[Knowledge][dry-run] %s page %s visual=%s metrics=%s%s",
                filename,
                entry["page"],
                ",".join(entry["signals"]),
                entry["metrics"],
                " (over the per-document cap)" if entry["skipped"] else "",
            )
        logger.info(
            "[Knowledge][dry-run] %s: %s/%s pages flagged as visual",
            filename,
            len(visual),
            len(pages),
        )
    return report


def _decode_text(raw_bytes: bytes) -> str:
    """Decodes a text file, accepting UTF-8 (with or without BOM) then Windows-1252.

    Args:
        raw_bytes (bytes): Raw file content.

    Returns:
        str: Decoded text.
    """
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        # [French Files] Legacy French text files are usually Windows-1252, a superset of Latin-1
        return raw_bytes.decode("cp1252", errors="replace")


def parse_document(raw_bytes: bytes, file_type: str, filename: str) -> ParsedDocument:
    """Parses and chunks a file according to its type.

    Args:
        raw_bytes (bytes): Raw file content.
        file_type (str): Normalized type key (``pdf``, ``markdown``, ``odt``).
        filename (str): File name written in every chunk header.

    Returns:
        ParsedDocument: Chunks and document metadata.

    Raises:
        DocumentProcessingError: If the format is unsupported or the file is unreadable.
    """
    options = chunking_options()
    try:
        if file_type == "pdf":
            blocks, pages = extract_pdf(raw_bytes, detection_options())
            chunks = chunk_blocks(blocks, filename, options)
            return ParsedDocument(
                chunks=chunks,
                metadata={"page_count": len(pages)},
                visual_pages=select_visual_pages(filename, pages),
                page_texts={page.page: page.text for page in pages},
                page_heading_paths=heading_paths_by_page(blocks),
            )
        if file_type == "markdown":
            blocks, front_matter = parse_markdown(_decode_text(raw_bytes))
            title = front_matter.get("title")
            chunks = chunk_blocks(
                blocks, filename, options, document_title=str(title) if title else None
            )
            return ParsedDocument(chunks=chunks, metadata={"front_matter": front_matter})
        if file_type in SPREADSHEET_TYPES:
            stem = filename.rsplit(".", 1)[0]
            grids = (
                read_csv(raw_bytes, stem)
                if file_type == "csv"
                else read_excel(raw_bytes, file_type)
            )
            tables = [table for grid in grids for table in extract_tables(grid)]
            if not tables:
                raise DocumentProcessingError("No table with data was found in this file.")
            return ParsedDocument(
                chunks=[],
                metadata={"sheets": [grid.name for grid in grids], "table_count": len(tables)},
                tables=tables,
            )
        if file_type == "odt":
            blocks, _ = parse_markdown(odt_to_markdown(raw_bytes))
            return ParsedDocument(chunks=chunk_blocks(blocks, filename, options))
    except ValueError as exc:
        raise DocumentProcessingError(str(exc)) from exc
    raise DocumentProcessingError(f"Files of type '{file_type}' are not supported yet.")


def to_langchain_documents(parsed: ParsedDocument, document: KnowledgeDocument) -> list[Document]:
    """Wraps chunks as LangChain documents carrying all tenant and citation metadata.

    Args:
        parsed (ParsedDocument): Parsed chunks.
        document (KnowledgeDocument): Source document row.

    Returns:
        list[Document]: Documents for the indexing API.
    """
    documents: list[Document] = []
    for position, chunk in enumerate(parsed.chunks):
        metadata: dict[str, Any] = {
            "workspace_id": document.workspace_id,
            "knowledge_base_id": document.knowledge_base_id,
            "document_id": document.id,
            "chunk_type": chunk.chunk_type,
            "page_number": chunk.page_start,
            "filename": document.filename,
            "file_type": document.file_type,
            "heading_path": chunk.heading_path,
            "position": position,
        }
        if chunk.page_end is not None and chunk.page_end != chunk.page_start:
            metadata["page_end"] = chunk.page_end
        metadata.update(chunk.extra)
        documents.append(Document(page_content=chunk.text, metadata=metadata))
    return documents


async def _add_visual_descriptions(
    db: Session,
    kb: KnowledgeBase,
    document: KnowledgeDocument,
    raw_bytes: bytes,
    parsed: ParsedDocument,
) -> None:
    """Describes the visual pages of a PDF and appends the descriptions as extra chunks.

    Vision problems (no model configured, missing key, failed page) never fail the document:
    the text chunks are indexed anyway and each page entry records what happened.

    Args:
        db (Session): Database session.
        kb (KnowledgeBase): Parent knowledge base.
        document (KnowledgeDocument): Document being indexed.
        raw_bytes (bytes): Raw PDF content.
        parsed (ParsedDocument): Parsed document, updated in place.
    """
    if get_settings().knowledge_detection_dry_run:
        return
    try:
        target = resolve_vision_target(db, kb)
    except KnowledgeConfigError as exc:
        logger.warning("[Knowledge] Vision disabled for %s: %s", document.filename, exc)
        for entry in parsed.visual_pages:
            entry["vision"] = "unavailable"
        return
    if target is None:
        return

    # [Usage] Vision calls are billed to the workspace and shown in Usage like chat calls
    set_telemetry_context(
        TelemetryContext(
            workspace_id=document.workspace_id,
            user_id=document.created_by,
            agent_id=kb.agent_id,
            kind="knowledge_vision",
            provider_config_id=target.provider_config_id,
            provider_name=target.provider,
        )
    )
    try:
        descriptions = await describe_pages(
            document.workspace_id,
            raw_bytes,
            document.content_sha256,
            parsed.visual_pages,
            parsed.page_texts,
            target,
        )
    finally:
        set_telemetry_context(None)

    by_page = {description.page: description for description in descriptions}
    for entry in parsed.visual_pages:
        result = by_page.get(int(entry["page"]))
        if result is None:
            continue
        entry["vision"] = "cached" if result.cached else ("described" if result.text else "failed")
        if result.error:
            entry["vision_error"] = result.error
    parsed.chunks.extend(
        visual_description_chunks(
            document.filename,
            descriptions,
            parsed.page_heading_paths,
            chunking_options(),
            target.cache_key,
        )
    )


def _set_status(
    db: Session, document: KnowledgeDocument, status: str, error: str | None = None
) -> None:
    """Persists a document status change.

    Args:
        db (Session): Database session.
        document (KnowledgeDocument): Document row.
        status (str): New status.
        error (str | None): Human-readable error for the ``failed`` status.
    """
    document.status = status
    document.error_message = error
    db.commit()


async def ingest_document(document_id: str) -> None:
    """Parses, chunks, embeds and indexes one document, recording its final status.

    Args:
        document_id (str): Knowledge document UUID.
    """
    db = SessionLocal()
    try:
        document = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == document_id).first()
        if document is None:
            return
        kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == document.knowledge_base_id).first()
        if kb is None:
            return
        _set_status(db, document, "processing")
        try:
            raw_bytes = await asyncio.to_thread(
                get_storage_backend().get_bytes, document.storage_key
            )
            if raw_bytes is None:
                raise DocumentProcessingError("The original file is missing from storage.")
            parsed = await asyncio.to_thread(
                parse_document, raw_bytes, document.file_type, document.filename
            )
            if parsed.visual_pages:
                await _add_visual_descriptions(db, kb, document, raw_bytes, parsed)
            if parsed.tables:
                parsed.chunks.extend(await asyncio.to_thread(_load_tables, document, parsed.tables))
            # [Calibration] Keep the detection report even when indexing cannot go further
            document.visual_pages = parsed.visual_pages
            db.commit()
            if not parsed.chunks:
                raise DocumentProcessingError(
                    "No text could be extracted from this file. Enable a vision model to read scanned pages."
                )
            embeddings = build_embeddings(resolve_embedding_target(db, kb))
            store = await get_vector_store(embeddings)
            result = await aindex(
                to_langchain_documents(parsed, document),
                PostgresRecordManager(knowledge_namespace(kb.id)),
                store,
                cleanup="incremental",
                source_id_key="document_id",
                key_encoder="sha256",
            )
            document.chunk_count = len(parsed.chunks)
            document.doc_metadata = parsed.metadata
            document.visual_pages = parsed.visual_pages
            document.processed_at = datetime.now(UTC)
            _set_status(db, document, "ready")
            logger.info(
                "[Knowledge] Indexed %s (%s): %s",
                document.filename,
                document.id,
                {key: result[key] for key in ("num_added", "num_skipped", "num_deleted")},
            )
        except (DocumentProcessingError, KnowledgeConfigError) as exc:
            db.rollback()
            _set_status(db, document, "failed", str(exc))
        except Exception as exc:
            db.rollback()
            logger.exception("[Knowledge] Ingestion failed for document %s", document_id)
            _set_status(
                db, document, "failed", f"Indexing failed: {type(exc).__name__}: {exc}"[:500]
            )
    finally:
        db.close()


async def _run_scheduled(document_id: str) -> None:
    """Runs one ingestion inside the per-process concurrency limit.

    Args:
        document_id (str): Knowledge document UUID.
    """
    global _document_slots
    if _document_slots is None:
        _document_slots = asyncio.Semaphore(_DOCUMENT_CONCURRENCY)
    try:
        async with _document_slots:
            await ingest_document(document_id)
    finally:
        _scheduled_ids.discard(document_id)


def schedule_ingestion(document_id: str) -> None:
    """Queues a document for background ingestion on the running event loop.

    Args:
        document_id (str): Knowledge document UUID.
    """
    if document_id in _scheduled_ids:
        return
    _scheduled_ids.add(document_id)
    task = asyncio.get_running_loop().create_task(_run_scheduled(document_id))
    _running_tasks.add(task)
    task.add_done_callback(_running_tasks.discard)


_CACHE_PURGE_INTERVAL_SECONDS = 24 * 3600


async def purge_vision_cache_periodically() -> None:
    """Deletes expired vision cache entries now, then once a day while the server runs."""
    while True:
        try:
            await asyncio.to_thread(purge_expired_vision_cache)
        except Exception:
            # [Resilience] A failed purge is retried on the next cycle; it must not stop the loop
            logger.exception("[Knowledge] Vision cache purge failed")
        await asyncio.sleep(_CACHE_PURGE_INTERVAL_SECONDS)


async def resume_pending_ingestions() -> int:
    """Re-queues documents interrupted by a restart.

    Returns:
        int: Number of documents queued.
    """
    db = SessionLocal()
    try:
        ids = [
            row[0]
            for row in db.query(KnowledgeDocument.id)
            .filter(KnowledgeDocument.status.in_(("pending", "processing")))
            .all()
        ]
    except Exception as exc:
        # [Startup Resilience] A missing table (migrations not applied yet) must not block boot
        logger.warning("[Knowledge] Could not resume pending ingestions: %s", exc)
        return 0
    finally:
        db.close()
    for document_id in ids:
        schedule_ingestion(document_id)
    return len(ids)


def _load_tables(document: KnowledgeDocument, tables: list[ExtractedTable]) -> list[ChunkDraft]:
    """Loads spreadsheet tables into SQL and builds their schema and row chunks.

    Tables from a previous ingestion of the same document are dropped first, so a reindex
    never leaves stale tables behind.

    Args:
        document (KnowledgeDocument): Source document.
        tables (list[ExtractedTable]): Extracted tables.

    Returns:
        list[ChunkDraft]: Schema chunks and row chunks of every table.
    """
    settings = get_settings()
    options = TableChunkOptions(
        chunk_tokens=settings.knowledge_chunk_tokens,
        rows_per_chunk=settings.knowledge_table_rows_per_chunk,
        max_embedded_rows=settings.knowledge_max_embedded_rows,
    )
    chunks: list[ChunkDraft] = []
    with SessionLocal() as db:
        connection = db.connection()
        ensure_workspace_schema(connection, document.workspace_id)
        drop_sql_tables(db, db.query(KnowledgeTable).filter_by(document_id=document.id).all())
        for table in tables:
            table_name = sql_table_name(document.filename, table, document.id)
            column_names = sql_column_names(table.columns)
            create_sql_table(connection, document.workspace_id, table_name, column_names, table)
            grant_reader(connection, document.workspace_id, table_name)
            db.add(
                KnowledgeTable(
                    workspace_id=document.workspace_id,
                    knowledge_base_id=document.knowledge_base_id,
                    document_id=document.id,
                    sheet_name=table.sheet,
                    table_index=table.index,
                    title=table.title,
                    schema_name=workspace_schema(document.workspace_id),
                    table_name=table_name,
                    columns=[
                        {"name": name, "label": label, "type": kind}
                        for name, label, kind in zip(
                            column_names, table.columns, table.types, strict=True
                        )
                    ],
                    row_count=len(table.rows),
                )
            )
            chunks.append(schema_chunk(document.filename, table, table_name, column_names))
            chunks.extend(row_chunks(document.filename, table, options))
        db.commit()
    return chunks


async def remove_document_chunks(kb: KnowledgeBase, document_id: str) -> None:
    """Deletes a document's chunks, index records and spreadsheet SQL tables.

    Args:
        kb (KnowledgeBase): Parent knowledge base.
        document_id (str): Knowledge document UUID.
    """
    record_manager = PostgresRecordManager(knowledge_namespace(kb.id))
    keys = await record_manager.alist_keys(group_ids=[document_id])
    db = SessionLocal()
    try:
        # [Every Dimension] A reindex may have left rows in another dimension's table
        for model in CHUNK_TABLE_BY_DIMENSION.values():
            db.query(model).filter(
                model.workspace_id == kb.workspace_id,
                model.document_id == document_id,
            ).delete(synchronize_session=False)
        drop_sql_tables(
            db,
            db.query(KnowledgeTable)
            .filter_by(workspace_id=kb.workspace_id, document_id=document_id)
            .all(),
        )
        db.commit()
    finally:
        db.close()
    await record_manager.adelete_keys(keys)


def clear_knowledge_base_index(db: Session, kb: KnowledgeBase) -> None:
    """Removes every chunk, index record and SQL table of a knowledge base.

    Args:
        db (Session): Database session (committed by the caller).
        kb (KnowledgeBase): Knowledge base to clear.
    """
    for model in CHUNK_TABLE_BY_DIMENSION.values():
        db.query(model).filter(
            model.workspace_id == kb.workspace_id,
            model.knowledge_base_id == kb.id,
        ).delete(synchronize_session=False)
    drop_sql_tables(
        db,
        db.query(KnowledgeTable)
        .filter_by(workspace_id=kb.workspace_id, knowledge_base_id=kb.id)
        .all(),
    )
    PostgresRecordManager(knowledge_namespace(kb.id)).delete_keys(
        PostgresRecordManager(knowledge_namespace(kb.id)).list_keys()
    )


def purge_knowledge_base(db: Session, kb: KnowledgeBase) -> None:
    """Deletes everything a knowledge base owns, before the base or its agent is deleted.

    Database cascades only reach rows: stored files, spreadsheet SQL tables, index records and
    the workspace's cached page descriptions are removed here.

    Args:
        db (Session): Database session (committed by the caller).
        kb (KnowledgeBase): Knowledge base to empty.
    """
    documents = (
        db.query(KnowledgeDocument).filter(KnowledgeDocument.knowledge_base_id == kb.id).all()
    )
    storage = get_storage_backend()
    for document in documents:
        if document.storage_key:
            storage.delete(document.storage_key)
    clear_knowledge_base_index(db, kb)
    hashes = {document.content_sha256 for document in documents}
    for document in documents:
        db.delete(document)
    db.flush()
    # [Privacy] Descriptions of a scanned page must not outlive the last copy of the file
    drop_unused_vision_cache(db, kb.workspace_id, hashes)
