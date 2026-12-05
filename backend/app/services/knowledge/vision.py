"""Descriptions of visual PDF pages by a vision model, with a persistent cache.

Only pages flagged by ``visual_detection`` reach this module. For each page the workspace cache
is read first (keyed by workspace, file hash, page and ``provider/model``), so re-uploading or
reindexing a document never pays twice for the same page. Cached descriptions leave with the
last document of the workspace that uses them, or after ``knowledge_vision_cache_ttl_days``
without use. On a miss, the page is rendered at about 150 DPI
and sent with its already extracted text to the chat model chosen for the agent, which is
asked to describe only what the text does not capture. Calls are throttled for free-tier quotas
and retried on quota or server errors; a page that still fails is logged and skipped, never
failing the whole document.
"""

import asyncio
import base64
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pymupdf
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import Agent, WorkspaceProviderConfig
from app.models.knowledge import KnowledgeBase, KnowledgeDocument, KnowledgeVisionCache
from app.services.knowledge.credentials import (
    KnowledgeConfigError,
    models_configs_for,
    normalize_provider_id,
    resolve_credentials,
)
from app.services.knowledge.embeddings import is_retryable_provider_error

logger = logging.getLogger(__name__)

VISION_PROVIDERS: frozenset[str] = frozenset(
    {"openai", "anthropic", "gemini", "mistral", "groq", "openrouter", "custom"}
)
VISION_PROBE_CODE = "4729"
RENDER_DPI = 150
_RETRY_ATTEMPTS = 5
_RETRY_BASE_DELAY_SECONDS = 4.0
# [Prompt Budget] Page text sent with the image so the model does not repeat it
_MAX_PAGE_TEXT_CHARS = 6000


@dataclass(frozen=True)
class VisionTarget:
    """Resolved vision model of a knowledge base.

    Attributes:
        provider (str): Chat provider id (``openai``, ``anthropic``, ``gemini``, ``custom``...).
        model (str): Model identifier.
        api_key (str | None): Workspace API key, if any.
        base_url (str | None): Endpoint URL, if any.
        headers (tuple[tuple[str, str], ...]): Extra HTTP headers of custom gateways.
        provider_config_id (str | None): Models configuration used, for usage pricing.
    """

    provider: str
    model: str
    api_key: str | None = None
    base_url: str | None = None
    headers: tuple[tuple[str, str], ...] = ()
    provider_config_id: str | None = None

    @property
    def cache_key(self) -> str:
        """Model identity stored in the description cache.

        Returns:
            str: ``provider/model``.
        """
        return f"{self.provider}/{self.model}"


@dataclass
class PageDescription:
    """Outcome of describing one page.

    Attributes:
        page (int): 1-based page number.
        text (str | None): Description, or None when the page could not be described.
        cached (bool): True when the description came from the cache.
        error (str | None): Final error message when the call failed.
    """

    page: int
    text: str | None
    cached: bool = False
    error: str | None = None


def build_vision_target(
    db: Session,
    workspace_id: str,
    provider_id: str,
    model: str,
    provider_config_id: str | None,
    api_key_encrypted: str | None,
    base_url: str | None,
) -> VisionTarget:
    """Resolves a vision model and its credentials.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID.
        provider_id (str): Chat provider id.
        model (str): Model identifier.
        provider_config_id (str | None): Models configuration to reuse, if any.
        api_key_encrypted (str | None): Own encrypted key when not reusing Models.
        base_url (str | None): Own endpoint URL when not reusing Models.

    Returns:
        VisionTarget: Resolved target.

    Raises:
        KnowledgeConfigError: If the provider is unknown or credentials are missing.
    """
    provider = normalize_provider_id(provider_id)
    if provider not in VISION_PROVIDERS:
        raise KnowledgeConfigError(f"Unsupported vision provider '{provider_id}'.")
    if not model.strip():
        raise KnowledgeConfigError("Choose a vision model.")
    credentials = resolve_credentials(
        db, workspace_id, provider, provider_config_id, api_key_encrypted, base_url
    )
    if provider == "custom" and not credentials.base_url:
        raise KnowledgeConfigError("A custom provider needs a base URL.")
    return VisionTarget(
        provider=provider,
        model=model.strip(),
        api_key=credentials.api_key,
        base_url=credentials.base_url,
        headers=credentials.headers,
        provider_config_id=credentials.provider_config_id,
    )


def resolve_vision_choice(
    db: Session,
    workspace_id: str,
    agent_id: str | None,
    provider_config_id: str | None,
    model: str | None,
) -> VisionTarget:
    """Resolves a vision model chosen among the chat models of Models, or the agent's own.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID; configurations of other workspaces are never used.
        agent_id (str | None): Agent whose chat model is used when ``model`` is None.
        provider_config_id (str | None): Models configuration of the chosen model.
        model (str | None): Chosen model, or None for the agent's chat model.

    Returns:
        VisionTarget: Resolved target with the workspace key.

    Raises:
        KnowledgeConfigError: If the configuration or agent is gone, or credentials are missing.
    """
    if model:
        config = (
            db.query(WorkspaceProviderConfig)
            .filter(
                WorkspaceProviderConfig.id == provider_config_id,
                WorkspaceProviderConfig.workspace_id == workspace_id,
            )
            .first()
            if provider_config_id
            else None
        )
        if config is None:
            raise KnowledgeConfigError(
                f"The provider of the vision model '{model}' was removed from Models."
            )
        return build_vision_target(
            db, workspace_id, config.provider_id, model, config.id, None, None
        )

    agent = (
        db.query(Agent).filter(Agent.id == agent_id, Agent.workspace_id == workspace_id).first()
        if agent_id
        else None
    )
    if agent is None or not agent.model_name:
        raise KnowledgeConfigError("The agent has no chat model to describe pages with.")
    config_id = agent.provider_config_id
    if not config_id and not agent.api_key_encrypted:
        # [Same Key As Chat] Agents without their own key use the workspace provider config
        configs = models_configs_for(db, workspace_id, normalize_provider_id(agent.provider_id))
        config_id = configs[0].id if configs else None
    return build_vision_target(
        db,
        workspace_id,
        agent.provider_id,
        agent.model_name,
        config_id,
        None if config_id else agent.api_key_encrypted,
        None if config_id else agent.base_url,
    )


def resolve_vision_target(db: Session, kb: KnowledgeBase) -> VisionTarget | None:
    """Resolves the vision model of a knowledge base.

    Args:
        db (Session): Database session.
        kb (KnowledgeBase): Knowledge base being indexed.

    Returns:
        VisionTarget | None: The vision model, or None when vision is off for this agent.

    Raises:
        KnowledgeConfigError: If the chosen model can no longer be resolved.
    """
    if not kb.vision_enabled:
        return None
    return resolve_vision_choice(
        db, kb.workspace_id, kb.agent_id, kb.vision_provider_config_id, kb.vision_model
    )


def build_vision_model(target: VisionTarget) -> BaseChatModel:
    """Instantiates the chat model used for page descriptions, for any provider.

    It reuses the provider layer of the agents (usage recording included) and always passes
    the workspace key explicitly, so the platform's own keys are never used.

    Args:
        target (VisionTarget): Resolved vision model.

    Returns:
        BaseChatModel: Chat model with deterministic sampling.
    """
    from app.providers.llm.base import ModelConfig
    from app.providers.llm.langchain_provider import LangChainModelProvider

    config = ModelConfig(
        provider_id=target.provider,
        model_name=target.model,
        temperature=0,
        api_key=target.api_key,
        base_url=target.base_url,
        provider_params={"default_headers": dict(target.headers)} if target.headers else {},
    )
    return LangChainModelProvider(config).chat_model


def _probe_image() -> bytes:
    """Renders a small image with a code that only a vision model can read.

    Returns:
        bytes: PNG image.
    """
    with pymupdf.open() as document:
        page = document.new_page(width=320, height=120)
        page.insert_text((24, 72), f"CODE {VISION_PROBE_CODE}", fontsize=34)
        return bytes(page.get_pixmap(dpi=96).tobytes("png"))


def check_vision_model(target: VisionTarget) -> None:
    """Checks that a model reads images by asking it for the code written in a probe image.

    Args:
        target (VisionTarget): Vision model to check.

    Raises:
        KnowledgeConfigError: If the call fails or the model cannot read the code.
    """
    encoded = base64.b64encode(_probe_image()).decode("ascii")
    message = HumanMessage(
        content=[
            {
                "type": "text",
                "text": "Which number is written in this image? Reply with the number only.",
            },
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
        ]
    )
    try:
        response = build_vision_model(target).invoke([message])
    except Exception as exc:
        raise KnowledgeConfigError(
            f"The model '{target.model}' could not read an image: {str(exc)[:300]}"
        ) from exc
    if VISION_PROBE_CODE not in _response_text(response.content):
        raise KnowledgeConfigError(
            f"The model '{target.model}' answered but could not read the test image; "
            "it does not seem to support images."
        )


def render_page_png(raw_bytes: bytes, page_number: int, dpi: int = RENDER_DPI) -> bytes:
    """Renders one PDF page as a PNG image.

    Args:
        raw_bytes (bytes): Raw PDF content.
        page_number (int): 1-based page number.
        dpi (int): Rendering resolution.

    Returns:
        bytes: PNG image.
    """
    with pymupdf.open(stream=raw_bytes, filetype="pdf") as document:
        pixmap = document[page_number - 1].get_pixmap(dpi=dpi)
        return bytes(pixmap.tobytes("png"))


def build_vision_messages(
    image_png: bytes, page_text: str, signals: list[str], language: str
) -> list[SystemMessage | HumanMessage]:
    """Builds the prompt asking for what the page text alone does not capture.

    Args:
        image_png (bytes): Rendered page.
        page_text (str): Text already extracted from the page.
        signals (list[str]): Detection signals that flagged the page.
        language (str): Language of the description.

    Returns:
        list[SystemMessage | HumanMessage]: Messages for a multimodal chat model.
    """
    scanned = "scanned" in signals
    instructions = (
        "You describe one page of a document so that it can be found by search and used to "
        "answer questions. Be factual and complete; never invent values.\n"
        "- Do not repeat the extracted text given below; describe only what it misses.\n"
        "- Charts: type, title, axes and units, series, trends and the key values you can read.\n"
        "- Diagrams: the elements and how they relate (flows, hierarchy, arrows).\n"
        "- Tables: rebuild them as Markdown tables with every readable cell.\n"
        "- Images: describe them only when they carry information.\n"
        f"Write the answer in {language}. Output only the description, without preamble."
    )
    if scanned:
        instructions += (
            "\n- This page looks scanned: first transcribe all of its text verbatim, keeping "
            "headings and lists, then describe any chart or diagram."
        )
    text_block = page_text.strip()[:_MAX_PAGE_TEXT_CHARS] or "(no extractable text)"
    encoded = base64.b64encode(image_png).decode("ascii")
    return [
        SystemMessage(content=instructions),
        HumanMessage(
            content=[
                {"type": "text", "text": f"Extracted text of this page:\n{text_block}"},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
            ]
        ),
    ]


def _read_cache(workspace_id: str, content_sha256: str, page: int, model_key: str) -> str | None:
    """Reads a cached page description of the workspace and marks it as used.

    Args:
        workspace_id (str): Workspace UUID; other workspaces' descriptions are never read.
        content_sha256 (str): File hash.
        page (int): 1-based page number.
        model_key (str): ``provider/model``.

    Returns:
        str | None: Cached description, if any.
    """
    with SessionLocal() as db:
        row = (
            db.query(KnowledgeVisionCache)
            .filter(
                KnowledgeVisionCache.workspace_id == workspace_id,
                KnowledgeVisionCache.content_sha256 == content_sha256,
                KnowledgeVisionCache.page_number == page,
                KnowledgeVisionCache.vision_model == model_key,
            )
            .first()
        )
        if row is None:
            return None
        # [Expiry] A hit pushes the entry's expiry back, so files in use stay cached
        row.last_used_at = datetime.now(UTC)
        db.commit()
        return row.description


def _write_cache(
    workspace_id: str, content_sha256: str, page: int, model_key: str, description: str
) -> None:
    """Stores a page description, ignoring a concurrent insert of the same key.

    Args:
        workspace_id (str): Workspace UUID that paid for the description.
        content_sha256 (str): File hash.
        page (int): 1-based page number.
        model_key (str): ``provider/model``.
        description (str): Description to cache.
    """
    with SessionLocal() as db:
        db.add(
            KnowledgeVisionCache(
                workspace_id=workspace_id,
                content_sha256=content_sha256,
                page_number=page,
                vision_model=model_key,
                description=description,
            )
        )
        try:
            db.commit()
        except IntegrityError:
            # [Race] Another ingestion of the same file stored it first; its value is equivalent
            db.rollback()


def drop_unused_vision_cache(db: Session, workspace_id: str, hashes: Iterable[str]) -> int:
    """Deletes cached descriptions of files that no document of the workspace uses anymore.

    Args:
        db (Session): Database session (committed by the caller); deleted documents must
            already be flushed.
        workspace_id (str): Workspace UUID.
        hashes (Iterable[str]): Hashes of the files that were just removed.

    Returns:
        int: Number of deleted cache entries.
    """
    candidates = set(hashes)
    if not candidates:
        return 0
    still_used = {
        row[0]
        for row in db.query(KnowledgeDocument.content_sha256)
        .filter(
            KnowledgeDocument.workspace_id == workspace_id,
            KnowledgeDocument.content_sha256.in_(candidates),
        )
        .all()
    }
    unused = candidates - still_used
    if not unused:
        return 0
    return (
        db.query(KnowledgeVisionCache)
        .filter(
            KnowledgeVisionCache.workspace_id == workspace_id,
            KnowledgeVisionCache.content_sha256.in_(unused),
        )
        .delete(synchronize_session=False)
    )


def purge_expired_vision_cache() -> int:
    """Deletes cached descriptions unused for longer than the configured lifetime.

    Returns:
        int: Number of deleted cache entries.
    """
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().knowledge_vision_cache_ttl_days)
    with SessionLocal() as db:
        deleted = (
            db.query(KnowledgeVisionCache)
            .filter(KnowledgeVisionCache.last_used_at < cutoff)
            .delete(synchronize_session=False)
        )
        db.commit()
    if deleted:
        logger.info("[Knowledge] Purged %s expired vision cache entries", deleted)
    return deleted


def _response_text(content: Any) -> str:
    """Flattens a chat model response into plain text.

    Args:
        content (Any): ``AIMessage.content`` (string or content blocks).

    Returns:
        str: Concatenated text.
    """
    if isinstance(content, str):
        return content.strip()
    parts = [
        block.get("text", "") if isinstance(block, dict) else str(block) for block in content or []
    ]
    return "".join(parts).strip()


async def _call_with_retry(model: BaseChatModel, messages: list[Any], page: int) -> str:
    """Invokes the vision model with exponential backoff on transient errors.

    Args:
        model (BaseChatModel): Vision model.
        messages (list[Any]): Prompt messages.
        page (int): Page number, for logs.

    Returns:
        str: Description text.

    Raises:
        Exception: The last error when retries are exhausted or not applicable.
    """
    for attempt in range(1, _RETRY_ATTEMPTS + 1):
        try:
            response = await model.ainvoke(messages)
            return _response_text(response.content)
        except Exception as exc:
            if attempt == _RETRY_ATTEMPTS or not is_retryable_provider_error(exc):
                raise
            delay = _RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1))
            logger.warning(
                "[Knowledge] Vision call for page %s failed (attempt %s/%s), retrying in %.0fs: %s",
                page,
                attempt,
                _RETRY_ATTEMPTS,
                delay,
                exc,
            )
            await asyncio.sleep(delay)
    raise RuntimeError("unreachable")


async def describe_pages(
    workspace_id: str,
    raw_bytes: bytes,
    content_sha256: str,
    pages: list[dict[str, Any]],
    page_texts: dict[int, str],
    target: VisionTarget,
    model: BaseChatModel | None = None,
) -> list[PageDescription]:
    """Describes visual pages, using the cache first and a bounded number of parallel calls.

    Args:
        workspace_id (str): Workspace UUID scoping the cache.
        raw_bytes (bytes): Raw PDF content.
        content_sha256 (str): File hash used as the cache key.
        pages (list[dict[str, Any]]): Visual page entries (``page``, ``signals``, ``skipped``).
        page_texts (dict[int, str]): Extracted text by page number.
        target (VisionTarget): Vision model.
        model (BaseChatModel | None): Chat model override, used by tests.

    Returns:
        list[PageDescription]: One result per non-skipped page, in page order.
    """
    settings = get_settings()
    vision_model = model or build_vision_model(target)
    slots = asyncio.Semaphore(settings.knowledge_vision_concurrency)

    async def describe(entry: dict[str, Any]) -> PageDescription:
        """Describes one page.

        Args:
            entry (dict[str, Any]): Visual page entry.

        Returns:
            PageDescription: Description, cache flag or error.
        """
        page = int(entry["page"])
        cached = await asyncio.to_thread(
            _read_cache, workspace_id, content_sha256, page, target.cache_key
        )
        if cached is not None:
            return PageDescription(page=page, text=cached, cached=True)
        async with slots:
            try:
                image = await asyncio.to_thread(render_page_png, raw_bytes, page)
                messages = build_vision_messages(
                    image,
                    page_texts.get(page, ""),
                    list(entry.get("signals", [])),
                    settings.knowledge_vision_language,
                )
                text = await _call_with_retry(vision_model, messages, page)
            except Exception as exc:
                # [Resilience] One failed page keeps its text; the document still gets indexed
                logger.warning("[Knowledge] Vision failed for page %s: %s", page, exc)
                return PageDescription(page=page, text=None, error=str(exc)[:300])
        if not text:
            return PageDescription(page=page, text=None, error="Empty description.")
        await asyncio.to_thread(
            _write_cache, workspace_id, content_sha256, page, target.cache_key, text
        )
        return PageDescription(page=page, text=text)

    selected = [entry for entry in pages if not entry.get("skipped")]
    return list(await asyncio.gather(*(describe(entry) for entry in selected)))
