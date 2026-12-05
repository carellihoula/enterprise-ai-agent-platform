"""Embedding providers for knowledge bases, behind LangChain's ``Embeddings`` interface.

Two free providers are supported: Gemini (user's own API key, 768-dimension output) and
Ollama (fully local, ``bge-m3`` at 1024 dimensions). Both are wrapped by
``KnowledgeEmbeddings``, which adds batching, retries on quota or server errors, the
document/query task distinction Gemini supports, and a strict dimension check so a vector of
the wrong size can never be written to or searched in a chunk table.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, replace
from typing import Any

from langchain_core.embeddings import Embeddings
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.knowledge import SUPPORTED_EMBEDDING_DIMENSIONS, KnowledgeBase
from app.services.knowledge.credentials import KnowledgeConfigError, resolve_credentials

logger = logging.getLogger(__name__)

# [Provider Families] Workspace provider ids mapped to the embedding API they expose
EMBEDDING_FAMILY_BY_PROVIDER_ID: dict[str, str] = {
    "gemini": "gemini",
    "google": "gemini",
    "openai": "openai",
    "mistral": "mistral",
    "mistralai": "mistral",
    "custom": "custom",
    "ollama": "ollama",
}
EMBEDDING_PROVIDERS: tuple[str, ...] = ("gemini", "openai", "mistral", "custom", "ollama")
# [Vector Size] Size requested from providers that can shorten their vectors
PREFERRED_DIMENSION: dict[str, int] = {"gemini": 768, "openai": 1024}
_RETRY_ATTEMPTS = 5
_RETRY_BASE_DELAY_SECONDS = 2.0
_RETRYABLE_MARKERS = (
    "429",
    "resource_exhausted",
    "rate limit",
    "quota",
    "500",
    "502",
    "503",
    "504",
    "unavailable",
    "timeout",
    "timed out",
    "connection",
)


@dataclass(frozen=True)
class EmbeddingTarget:
    """Resolved embedding configuration of a knowledge base.

    Attributes:
        provider (str): Embedding family (``gemini``, ``openai``, ``mistral``, ``custom``,
            ``ollama``).
        model (str): Embedding model identifier.
        dimension (int): Expected vector dimension; 0 while it is still being measured.
        api_key (str | None): Provider API key, if any.
        base_url (str | None): Endpoint URL (custom gateways, Ollama), if any.
        headers (tuple[tuple[str, str], ...]): Extra HTTP headers of custom gateways.
    """

    provider: str
    model: str
    dimension: int
    api_key: str | None = None
    base_url: str | None = None
    headers: tuple[tuple[str, str], ...] = ()

    @property
    def cache_key(self) -> tuple[Any, ...]:
        """Identity used to share one vector store between knowledge bases.

        Returns:
            tuple[Any, ...]: Provider, model, dimension and endpoint.
        """
        return (
            self.provider,
            self.model,
            self.dimension,
            self.base_url,
            self.api_key,
            self.headers,
        )

    @property
    def can_shorten_vectors(self) -> bool:
        """Whether the provider can return vectors of a requested size.

        Returns:
            bool: True for Gemini and OpenAI ``text-embedding-3`` models.
        """
        return self.provider == "gemini" or (
            self.provider == "openai" and self.model.startswith("text-embedding-3")
        )


def is_retryable_provider_error(exc: Exception) -> bool:
    """Decides whether a provider error is transient (quota, server error, network).

    Args:
        exc (Exception): Error raised by the provider client.

    Returns:
        bool: True when retrying later may succeed.
    """
    message = f"{type(exc).__name__} {exc}".lower()
    return any(marker in message for marker in _RETRYABLE_MARKERS)


class KnowledgeEmbeddings(Embeddings):
    """Batching, retrying and dimension-checking wrapper around a LangChain embeddings model.

    Attributes:
        inner (Embeddings): Provider embeddings implementation.
        target (EmbeddingTarget): Provider, model and expected dimension.
        batch_size (int): Texts sent per provider request.
    """

    def __init__(self, inner: Embeddings, target: EmbeddingTarget, batch_size: int) -> None:
        """Initializes the wrapper.

        Args:
            inner (Embeddings): Provider embeddings implementation.
            target (EmbeddingTarget): Provider, model and expected dimension.
            batch_size (int): Texts sent per provider request.
        """
        self.inner = inner
        self.target = target
        self.batch_size = batch_size

    def _call_with_retry(self, label: str, func: Any, *args: Any, **kwargs: Any) -> Any:
        """Calls the provider with exponential backoff on transient errors.

        Args:
            label (str): Operation name for logs.
            func (Any): Provider method to call.
            *args (Any): Positional arguments for the call.
            **kwargs (Any): Keyword arguments for the call.

        Returns:
            Any: Provider result.

        Raises:
            Exception: The last provider error when retries are exhausted or not applicable.
        """
        for attempt in range(1, _RETRY_ATTEMPTS + 1):
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                if attempt == _RETRY_ATTEMPTS or not is_retryable_provider_error(exc):
                    raise
                delay = _RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "[Knowledge] %s embedding %s failed (attempt %s/%s), retrying in %.0fs: %s",
                    self.target.provider,
                    label,
                    attempt,
                    _RETRY_ATTEMPTS,
                    delay,
                    exc,
                )
                time.sleep(delay)
        raise RuntimeError("unreachable")

    def _check_dimension(self, vectors: list[list[float]]) -> list[list[float]]:
        """Ensures every vector matches the knowledge base dimension.

        Args:
            vectors (list[list[float]]): Vectors returned by the provider.

        Returns:
            list[list[float]]: The same vectors.

        Raises:
            KnowledgeConfigError: If a vector has an unexpected dimension.
        """
        for vector in vectors:
            # [Probe] A zero dimension means the size is being measured, not checked
            if self.target.dimension and len(vector) != self.target.dimension:
                raise KnowledgeConfigError(
                    f"The embedding model '{self.target.model}' returned vectors of size "
                    f"{len(vector)}, but this knowledge base expects {self.target.dimension}. "
                    "Pick a matching dimension or another model, then reindex."
                )
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embeds chunk texts in batches.

        Args:
            texts (list[str]): Chunk texts.

        Returns:
            list[list[float]]: One vector per text.
        """
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            if self.target.provider == "gemini":
                result = self._call_with_retry(
                    "documents",
                    self.inner.embed_documents,
                    batch,
                    task_type="RETRIEVAL_DOCUMENT",
                    output_dimensionality=self.target.dimension or None,
                )
            else:
                result = self._call_with_retry("documents", self.inner.embed_documents, batch)
            vectors.extend(self._check_dimension(result))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """Embeds a search query.

        Args:
            text (str): User question or search query.

        Returns:
            list[float]: Query vector.
        """
        if self.target.provider == "gemini":
            vector = self._call_with_retry(
                "query",
                self.inner.embed_query,
                text,
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=self.target.dimension or None,
            )
        else:
            vector = self._call_with_retry("query", self.inner.embed_query, text)
        return self._check_dimension([vector])[0]

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        """Async variant running the batched, retried call in a worker thread.

        Args:
            texts (list[str]): Chunk texts.

        Returns:
            list[list[float]]: One vector per text.
        """
        return await asyncio.to_thread(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        """Async variant of ``embed_query``.

        Args:
            text (str): User question or search query.

        Returns:
            list[float]: Query vector.
        """
        return await asyncio.to_thread(self.embed_query, text)


def embedding_family(provider_id: str) -> str | None:
    """Maps a provider id to the embedding API it exposes.

    Args:
        provider_id (str): Provider id (``openai``, ``mistralai``, ``custom``, ...).

    Returns:
        str | None: Embedding family, or None for providers without embeddings
        (Anthropic, Groq, OpenRouter).
    """
    return EMBEDDING_FAMILY_BY_PROVIDER_ID.get(provider_id.lower().strip())


def build_embedding_target(
    db: Session,
    workspace_id: str,
    provider: str,
    model: str,
    dimension: int,
    provider_config_id: str | None,
    api_key_encrypted: str | None,
    base_url: str | None,
) -> EmbeddingTarget:
    """Resolves an embedding model and its credentials.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID.
        provider (str): Embedding family.
        model (str): Embedding model identifier.
        dimension (int): Expected vector size, or 0 when it has to be measured.
        provider_config_id (str | None): Models configuration to reuse, if any.
        api_key_encrypted (str | None): Own encrypted key when not reusing Models.
        base_url (str | None): Own endpoint URL when not reusing Models.

    Returns:
        EmbeddingTarget: Resolved target.

    Raises:
        KnowledgeConfigError: If the provider has no embeddings or credentials are missing.
    """
    if provider not in EMBEDDING_PROVIDERS:
        raise KnowledgeConfigError(f"The provider '{provider}' does not offer embeddings.")
    if not model.strip():
        raise KnowledgeConfigError("Choose an embedding model.")
    credentials = resolve_credentials(
        db, workspace_id, provider, provider_config_id, api_key_encrypted, base_url
    )
    endpoint = credentials.base_url
    if provider == "ollama":
        # [Local Mode] Without an endpoint, Ollama runs next to the platform
        endpoint = (endpoint or get_settings().ollama_base_url).rstrip("/").removesuffix("/v1")
    if provider == "custom" and not endpoint:
        raise KnowledgeConfigError("A custom provider needs a base URL.")
    return EmbeddingTarget(
        provider=provider,
        model=model.strip(),
        dimension=dimension,
        api_key=credentials.api_key,
        base_url=endpoint,
        headers=credentials.headers,
    )


def resolve_embedding_target(db: Session, kb: KnowledgeBase) -> EmbeddingTarget:
    """Resolves the embedding model that indexed a knowledge base, for indexing or search.

    The model and size come from the knowledge base itself, so search always uses the exact
    model the documents were indexed with; the key comes from its Models configuration.

    Args:
        db (Session): Database session.
        kb (KnowledgeBase): Knowledge base.

    Returns:
        EmbeddingTarget: Resolved configuration.

    Raises:
        KnowledgeConfigError: If the Models configuration was removed or has no key.
    """
    if kb.embedding_dim not in SUPPORTED_EMBEDDING_DIMENSIONS:
        raise KnowledgeConfigError(f"Unsupported embedding dimension {kb.embedding_dim}.")
    if not kb.embedding_provider_config_id:
        raise KnowledgeConfigError(
            "The provider of this agent's embedding model was removed from Models. Pick another "
            "embedding model for the agent."
        )
    return build_embedding_target(
        db,
        kb.workspace_id,
        kb.embedding_provider,
        kb.embedding_model,
        kb.embedding_dim,
        kb.embedding_provider_config_id,
        None,
        None,
    )


def build_embeddings(target: EmbeddingTarget) -> KnowledgeEmbeddings:
    """Instantiates the LangChain embeddings integration for a resolved target.

    Args:
        target (EmbeddingTarget): Resolved provider configuration.

    Returns:
        KnowledgeEmbeddings: Wrapped embeddings ready for indexing and search.
    """
    settings = get_settings()
    secret = SecretStr(target.api_key) if target.api_key else None
    inner: Embeddings
    if target.provider == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        inner = GoogleGenerativeAIEmbeddings(
            model=target.model,
            api_key=secret,
            output_dimensionality=target.dimension or None,
        )
    elif target.provider == "openai":
        from langchain_openai import OpenAIEmbeddings

        inner = OpenAIEmbeddings(
            model=target.model,
            api_key=secret,
            base_url=target.base_url,
            dimensions=target.dimension or None if target.can_shorten_vectors else None,
        )
    elif target.provider == "mistral":
        from langchain_mistralai import MistralAIEmbeddings

        # [Key Required] resolve_credentials refuses Mistral without a key, so it is always set
        inner = MistralAIEmbeddings(model=target.model, api_key=secret or SecretStr(""))
    elif target.provider == "custom":
        from langchain_openai import OpenAIEmbeddings

        inner = OpenAIEmbeddings(
            model=target.model,
            # [Keyless Gateways] Local servers ignore the key but the client requires one
            api_key=secret or SecretStr("not-needed"),
            base_url=target.base_url,
            default_headers=dict(target.headers) or None,
            # [Raw Text] Non-OpenAI models do not understand pre-tokenized input
            check_embedding_ctx_length=False,
            tiktoken_enabled=False,
        )
    else:
        from langchain_ollama import OllamaEmbeddings

        inner = OllamaEmbeddings(model=target.model, base_url=target.base_url)
    return KnowledgeEmbeddings(inner, target, settings.knowledge_embedding_batch_size)


def measure_dimension(target: EmbeddingTarget) -> int:
    """Embeds a probe sentence to validate credentials and learn the vector size.

    Providers that can shorten their vectors are asked for the preferred size first.

    Args:
        target (EmbeddingTarget): Target with ``dimension`` 0 or a requested size.

    Returns:
        int: Vector size returned by the model.

    Raises:
        KnowledgeConfigError: If the model cannot be reached or returns an unsupported size.
    """
    requested = PREFERRED_DIMENSION.get(target.provider, 0) if target.can_shorten_vectors else 0
    probe_target = replace(target, dimension=requested)
    try:
        vector = build_embeddings(probe_target).embed_query("Dimension check for a knowledge base.")
    except KnowledgeConfigError:
        raise
    except Exception as exc:
        raise KnowledgeConfigError(
            f"The embedding model '{target.model}' could not be reached: {str(exc)[:300]}"
        ) from exc
    size = len(vector)
    if size not in SUPPORTED_EMBEDDING_DIMENSIONS:
        supported = " or ".join(str(d) for d in SUPPORTED_EMBEDDING_DIMENSIONS)
        raise KnowledgeConfigError(
            f"The model '{target.model}' returns {size}-dimension vectors; this platform stores "
            f"{supported}. Pick another embedding model."
        )
    return size
