"""Public model catalog: prices and capabilities of known models, from LiteLLM's model map.

LiteLLM ships a maintained map of several thousand models (token prices, context size,
reasoning, tool calling, PDF input). The platform reads it locally, with no network call, to:

- know whether a model accepts reasoning parameters, instead of guessing from its name;
- price calls out of the box when a workspace has not set its own price.

A workspace price always wins over the catalog; the catalog only fills the gaps.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from typing import Any

logger = logging.getLogger(__name__)

# [Provider Ids] Platform provider ids and the prefix LiteLLM uses for the same vendor
LITELLM_PREFIXES: dict[str, str] = {
    "openai": "",
    "anthropic": "anthropic/",
    "claude": "anthropic/",
    "gemini": "gemini/",
    "google": "gemini/",
    "mistral": "mistral/",
    "mistralai": "mistral/",
    "groq": "groq/",
    "openrouter": "openrouter/",
}

# [Strict Matching] The vendor the catalog must list a model under, so that a model name
# never borrows another vendor's prices or capabilities
_CATALOG_VENDOR: dict[str, str] = {
    "openai": "openai",
    "anthropic": "anthropic",
    "claude": "anthropic",
    "gemini": "gemini",
    "google": "gemini",
    "mistral": "mistral",
    "mistralai": "mistral",
    "groq": "groq",
    "openrouter": "openrouter",
}

_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class ModelCapabilities:
    """What the catalog knows about one model.

    Attributes:
        catalog_id (str): The model's key in the LiteLLM map.
        supports_reasoning (bool): Accepts reasoning or thinking parameters.
        supports_tools (bool): Supports tool (function) calling.
        supports_pdf (bool): Accepts PDF documents as input.
        max_input_tokens (int | None): Context window, when known.
        input_per_mtok (Decimal | None): USD per million prompt tokens.
        output_per_mtok (Decimal | None): USD per million completion tokens.
        cache_read_per_mtok (Decimal | None): USD per million cached prompt tokens.
        cache_write_per_mtok (Decimal | None): USD per million cache-write tokens.
    """

    catalog_id: str
    supports_reasoning: bool
    supports_tools: bool
    supports_pdf: bool
    max_input_tokens: int | None
    input_per_mtok: Decimal | None
    output_per_mtok: Decimal | None
    cache_read_per_mtok: Decimal | None
    cache_write_per_mtok: Decimal | None


def catalog_version() -> str:
    """Returns the version of the model map in use, stored with catalog-priced calls.

    Returns:
        str: ``litellm-<version>``, or ``litellm-unknown``.
    """
    try:
        return f"litellm-{version('litellm')}"
    except PackageNotFoundError:
        return "litellm-unknown"


@lru_cache(maxsize=1)
def _model_map() -> dict[str, dict[str, Any]]:
    """Loads LiteLLM's bundled model map once.

    Returns:
        dict[str, dict[str, Any]]: Model id to model information; empty if unavailable.
    """
    try:
        import litellm

        return dict(litellm.model_cost)
    except Exception as exc:
        # [Optional Data] The platform works without the catalog, only less informed
        logger.warning(f"[Model Catalog] LiteLLM model map unavailable: {exc}")
        return {}


def litellm_model_id(provider_id: str, model_name: str) -> str:
    """Builds the LiteLLM model id of a platform provider and model.

    Args:
        provider_id (str): Platform provider id (openai, anthropic, gemini, ...).
        model_name (str): Model name as configured, possibly already prefixed.

    Returns:
        str: Id such as ``anthropic/claude-sonnet-4-5``, or the model name unchanged for
        providers the catalog does not map.
    """
    prefix = LITELLM_PREFIXES.get(provider_id.lower())
    if prefix is None or not prefix or model_name.startswith(prefix):
        return model_name
    return f"{prefix}{model_name}"


def _per_mtok(value: Any) -> Decimal | None:
    """Converts a per-token USD price into a per-million-tokens price.

    Args:
        value (Any): Price per token from the map, or None.

    Returns:
        Decimal | None: Price per million tokens, or None when absent.
    """
    if value is None:
        return None
    try:
        return Decimal(str(value)) * _MILLION
    except (ArithmeticError, ValueError):
        return None


def lookup(provider_id: str, model_name: str) -> ModelCapabilities | None:
    """Finds a model in the catalog.

    Args:
        provider_id (str): Platform provider id.
        model_name (str): Model name as configured.

    Returns:
        ModelCapabilities | None: The model's data, or None for custom providers and
        models the catalog does not list.
    """
    if provider_id.lower() not in LITELLM_PREFIXES or not model_name:
        return None
    models = _model_map()
    vendor = _CATALOG_VENDOR[provider_id.lower()]
    for key in dict.fromkeys((litellm_model_id(provider_id, model_name), model_name)):
        info = models.get(key)
        if not info or info.get("litellm_provider") != vendor:
            continue
        return ModelCapabilities(
            catalog_id=key,
            supports_reasoning=bool(info.get("supports_reasoning")),
            supports_tools=bool(info.get("supports_function_calling")),
            supports_pdf=bool(info.get("supports_pdf_input")),
            max_input_tokens=info.get("max_input_tokens"),
            input_per_mtok=_per_mtok(info.get("input_cost_per_token")),
            output_per_mtok=_per_mtok(info.get("output_cost_per_token")),
            cache_read_per_mtok=_per_mtok(info.get("cache_read_input_token_cost")),
            cache_write_per_mtok=_per_mtok(info.get("cache_creation_input_token_cost")),
        )
    return None


def supports_reasoning(provider_id: str, model_name: str) -> bool | None:
    """Tells whether a model accepts reasoning parameters, when the catalog knows it.

    Args:
        provider_id (str): Platform provider id.
        model_name (str): Model name.

    Returns:
        bool | None: The catalog's answer, or None for an unknown model.
    """
    info = lookup(provider_id, model_name)
    return info.supports_reasoning if info is not None else None
