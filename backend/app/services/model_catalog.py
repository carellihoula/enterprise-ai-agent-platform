"""Read-only catalog of known models: names, context window, capabilities and list prices.

The data is a reduced copy of LiteLLM's public model list, bundled with the platform and
refreshed with ``backend/scripts/update_model_catalog.py``. It only suggests: people can still
type any model name, and prices are pre-filled, never applied without being saved.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "model_catalog.json"


class CatalogModel(BaseModel):
    """One model of the catalog.

    Attributes:
        provider (str): Provider identifier, as used in the platform.
        model (str): Model name to send to the provider.
        mode (str): ``chat`` or ``embedding``.
        context_window (int | None): Maximum prompt tokens.
        max_output_tokens (int | None): Maximum answer tokens.
        input (float | None): List price in USD per million prompt tokens.
        output (float | None): List price in USD per million answer tokens.
        cache_read (float | None): List price per million cached prompt tokens.
        cache_write (float | None): List price per million cache-write tokens.
        capabilities (list[str]): Among ``tools``, ``vision`` and ``reasoning``.
        deprecation_date (str | None): Date the provider retires the model.
        deprecated (bool): Whether that date has passed.
    """

    provider: str
    model: str
    mode: str
    context_window: int | None = None
    max_output_tokens: int | None = None
    input: float | None = None
    output: float | None = None
    cache_read: float | None = None
    cache_write: float | None = None
    capabilities: list[str] = Field(default_factory=list)
    deprecation_date: str | None = None
    deprecated: bool = False


class CatalogInfo(BaseModel):
    """Where the catalog comes from.

    Attributes:
        source (str): Exact upstream file the copy was made from.
        license (str): Upstream license.
        updated_at (str): Date of the copy.
    """

    source: str
    license: str
    updated_at: str


@lru_cache(maxsize=1)
def _load() -> tuple[CatalogInfo, tuple[CatalogModel, ...]]:
    """Reads the bundled catalog once.

    Returns:
        tuple[CatalogInfo, tuple[CatalogModel, ...]]: Origin and models.
    """
    raw = json.loads(CATALOG_PATH.read_text())
    today = date.today().isoformat()
    models = tuple(
        CatalogModel(
            **entry,
            deprecated=bool(entry.get("deprecation_date"))
            and str(entry["deprecation_date"]) <= today,
        )
        for entry in raw["models"]
    )
    info = CatalogInfo(source=raw["source"], license=raw["license"], updated_at=raw["updated_at"])
    return info, models


def catalog_info() -> CatalogInfo:
    """Returns where the catalog comes from.

    Returns:
        CatalogInfo: Source, license and date of the copy.
    """
    return _load()[0]


def _key(name: str, provider: str) -> str:
    """Normalizes a model name for matching.

    Args:
        name (str): Model name as typed or recorded.
        provider (str): Provider identifier, stripped when used as a prefix.

    Returns:
        str: Lower-cased name without the ``models/`` or ``<provider>/`` prefix.
    """
    key = name.strip().lower().removeprefix("models/")
    return key.removeprefix(f"{provider}/")


def suggest_models(provider_id: str, mode: str = "chat") -> list[CatalogModel]:
    """Lists the catalog models of one provider, current ones first.

    Args:
        provider_id (str): Provider identifier.
        mode (str, optional): ``chat`` or ``embedding``. Defaults to ``chat``.

    Returns:
        list[CatalogModel]: Matching models; empty for providers the catalog does not know,
            such as custom OpenAI-compatible servers.
    """
    provider = provider_id.strip().lower()
    models = [m for m in _load()[1] if m.provider == provider and m.mode == mode]
    # [Relevance] Retired models stay listed for existing setups, but never ahead of current ones
    return sorted(models, key=lambda m: (m.deprecated, m.model))


def find_model(provider_id: str, model: str) -> CatalogModel | None:
    """Looks up one model of a provider.

    Args:
        provider_id (str): Provider identifier.
        model (str): Model name, with or without a provider prefix.

    Returns:
        CatalogModel | None: The entry, or None when the catalog does not know the model.
    """
    provider = provider_id.strip().lower()
    wanted = _key(model, provider)
    return next(
        (m for m in _load()[1] if m.provider == provider and _key(m.model, provider) == wanted),
        None,
    )
