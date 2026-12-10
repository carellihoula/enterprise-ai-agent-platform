"""User-defined LLM pricing and cost computation for usage accounting.

Each workspace can define token prices per provider model in the UI; they always win. Until
it does, the public list price from the model catalog (LiteLLM's model map) applies, so costs
show from the first call. Costs are computed when an ``LlmCall`` row is written and frozen
together with the price version (``catalog:...`` for catalog prices), so later price edits
never rewrite already-priced history. Calls on models neither priced nor in the catalog
(custom providers, unknown models) are stored with a ``None`` cost and can be backfilled once
a price is defined.
"""

import threading
import time
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.observability import LlmCall, ModelPrice
from app.providers.llm import model_catalog

_MILLION = Decimal(1_000_000)

# [Hot Path] Prices are read on every LLM call; a short TTL keeps lookups off the database
# while bounding staleness for workers that did not receive an explicit invalidation
_CACHE_TTL_SECONDS = 30.0


@dataclass(frozen=True)
class PriceRates:
    """USD prices per million tokens resolved for one call.

    Args:
        input_per_mtok (Decimal): Price of uncached prompt tokens.
        output_per_mtok (Decimal): Price of completion tokens (reasoning tokens included).
        cache_read_per_mtok (Decimal | None, optional): Price of cached prompt tokens;
            None bills them at the input price.
        cache_write_per_mtok (Decimal | None, optional): Price of cache-write tokens;
            None bills them at the input price.
        version (str, optional): Identifier of the price revision, stored on priced calls.
    """

    input_per_mtok: Decimal
    output_per_mtok: Decimal
    cache_read_per_mtok: Decimal | None = None
    cache_write_per_mtok: Decimal | None = None
    version: str = ""


@dataclass(frozen=True)
class UsageCounts:
    """Normalized token counts for a single LLM call.

    Args:
        input_tokens (int): Total prompt tokens, including cached and cache-write tokens.
        output_tokens (int): Completion tokens, including reasoning tokens.
        cached_input_tokens (int, optional): Prompt tokens read from cache. Defaults to 0.
        cache_write_tokens (int, optional): Prompt tokens written to cache. Defaults to 0.
    """

    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0
    cache_write_tokens: int = 0


def normalize_model_name(model: str) -> str:
    """Normalizes a provider model identifier so equivalent spellings share one price.

    Args:
        model (str): Raw model identifier (e.g. ``models/gemini-2.5-flash``).

    Returns:
        str: Lower-cased identifier without the Gemini ``models/`` path prefix.
    """
    name = model.strip().lower()
    return name.removeprefix("models/")


def normalize_provider_id(provider_id: str) -> str:
    """Normalizes a provider identifier for price matching.

    Args:
        provider_id (str): Raw provider identifier.

    Returns:
        str: Lower-cased, trimmed provider identifier.
    """
    return provider_id.strip().lower()


def rates_from_price(price: ModelPrice) -> PriceRates:
    """Converts a stored price row into immutable rates.

    Args:
        price (ModelPrice): Stored workspace price.

    Returns:
        PriceRates: Rates carrying a version string such as ``1a2b3c4d.v3``.
    """
    return PriceRates(
        input_per_mtok=Decimal(price.input_per_mtok),
        output_per_mtok=Decimal(price.output_per_mtok),
        cache_read_per_mtok=(
            Decimal(price.cache_read_per_mtok) if price.cache_read_per_mtok is not None else None
        ),
        cache_write_per_mtok=(
            Decimal(price.cache_write_per_mtok) if price.cache_write_per_mtok is not None else None
        ),
        version=f"{price.id[:8]}.v{price.version}",
    )


def compute_cost_usd(rates: PriceRates, usage: UsageCounts) -> Decimal:
    """Computes the USD cost of a call from normalized token counts.

    Args:
        rates (PriceRates): Resolved price rates.
        usage (UsageCounts): Normalized token counts.

    Returns:
        Decimal: Cost in USD quantized to 1e-8.
    """
    cache_read = (
        rates.cache_read_per_mtok if rates.cache_read_per_mtok is not None else rates.input_per_mtok
    )
    cache_write = (
        rates.cache_write_per_mtok
        if rates.cache_write_per_mtok is not None
        else rates.input_per_mtok
    )
    # [Normalization] LangChain reports input_tokens inclusive of cache reads and writes
    uncached = max(usage.input_tokens - usage.cached_input_tokens - usage.cache_write_tokens, 0)
    total = (
        Decimal(uncached) * rates.input_per_mtok
        + Decimal(usage.cached_input_tokens) * cache_read
        + Decimal(usage.cache_write_tokens) * cache_write
        + Decimal(usage.output_tokens) * rates.output_per_mtok
    ) / _MILLION
    return total.quantize(Decimal("0.00000001"))


class _PriceCache:
    """Thread-safe TTL cache of resolved rates keyed by workspace, provider, and model."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, ...], tuple[float, PriceRates | None]] = {}
        self._lock = threading.Lock()

    def get(self, key: tuple[str, ...]) -> tuple[bool, PriceRates | None]:
        """Returns a cached entry if still fresh.

        Args:
            key (tuple[str, ...]): ``(workspace_id, provider_config_id, provider_id, model)``.

        Returns:
            tuple[bool, PriceRates | None]: ``(hit, rates)``; rates may be None for a cached miss.
        """
        with self._lock:
            entry = self._entries.get(key)
        if entry is None or time.monotonic() - entry[0] > _CACHE_TTL_SECONDS:
            return False, None
        return True, entry[1]

    def put(self, key: tuple[str, ...], rates: PriceRates | None) -> None:
        """Stores rates (or a miss) for a key.

        Args:
            key (tuple[str, ...]): ``(workspace_id, provider_config_id, provider_id, model)``.
            rates (PriceRates | None): Resolved rates, or None when unpriced.
        """
        with self._lock:
            self._entries[key] = (time.monotonic(), rates)

    def invalidate_workspace(self, workspace_id: str) -> None:
        """Drops every cached entry of a workspace after a price change.

        Args:
            workspace_id (str): Workspace whose prices changed.
        """
        with self._lock:
            for key in [k for k in self._entries if k[0] == workspace_id]:
                del self._entries[key]


price_cache = _PriceCache()


def find_price(
    db: Session,
    workspace_id: str,
    provider_id: str,
    provider_config_id: str | None,
    model: str,
) -> ModelPrice | None:
    """Finds the price applying to a call, without caching.

    A price set on the call's provider configuration wins. Otherwise a provider-level price
    (defined for providers used through environment keys) applies, except for custom
    providers, whose model names are only meaningful within one configuration.

    Args:
        db (Session): Active database session.
        workspace_id (str): Workspace that made the call.
        provider_id (str): Provider adapter identifier used for the call.
        provider_config_id (str | None): Provider configuration used, if any.
        model (str): Model identifier used for the call.

    Returns:
        ModelPrice | None: Applicable price, or None when the model is unpriced.
    """
    provider = normalize_provider_id(provider_id)
    name = normalize_model_name(model)
    if provider_config_id:
        price = db.scalar(
            select(ModelPrice).where(
                ModelPrice.workspace_id == workspace_id,
                ModelPrice.provider_config_id == provider_config_id,
                ModelPrice.model == name,
            )
        )
        if price is not None:
            return price
    if provider == "custom":
        return None
    return db.scalar(
        select(ModelPrice).where(
            ModelPrice.workspace_id == workspace_id,
            ModelPrice.provider_config_id.is_(None),
            ModelPrice.provider_id == provider,
            ModelPrice.model == name,
        )
    )


def resolve_rates(
    db: Session,
    workspace_id: str,
    provider_id: str,
    provider_config_id: str | None,
    model: str,
) -> PriceRates | None:
    """Finds the rates applying to a call, using the TTL cache.

    Args:
        db (Session): Active database session.
        workspace_id (str): Workspace that made the call.
        provider_id (str): Provider adapter identifier used for the call.
        provider_config_id (str | None): Provider configuration used, if any.
        model (str): Model identifier used for the call.

    Returns:
        PriceRates | None: Rates, or None when the workspace has not priced this model.
    """
    key = (
        workspace_id,
        provider_config_id or "",
        normalize_provider_id(provider_id),
        normalize_model_name(model),
    )
    hit, cached = price_cache.get(key)
    if hit:
        return cached
    price = find_price(db, workspace_id, provider_id, provider_config_id, model)
    if price is not None:
        rates: PriceRates | None = rates_from_price(price)
    elif get_settings().model_catalog_prices:
        rates = catalog_rates(provider_id, model)
    else:
        rates = None
    price_cache.put(key, rates)
    return rates


def catalog_rates(provider_id: str, model: str) -> PriceRates | None:
    """Public list prices of a model, used until the workspace sets its own price.

    Args:
        provider_id (str): Provider adapter identifier used for the call.
        model (str): Model identifier used for the call.

    Returns:
        PriceRates | None: Catalog rates versioned ``catalog:<map version>``, or None for
        custom providers and models the catalog does not list.
    """
    info = model_catalog.lookup(provider_id, model)
    if info is None or info.input_per_mtok is None or info.output_per_mtok is None:
        return None
    return PriceRates(
        input_per_mtok=info.input_per_mtok,
        output_per_mtok=info.output_per_mtok,
        cache_read_per_mtok=info.cache_read_per_mtok,
        cache_write_per_mtok=info.cache_write_per_mtok,
        version=f"catalog:{model_catalog.catalog_version()}",
    )


def backfill_unpriced_calls(db: Session, workspace_id: str) -> int:
    """Prices every unpriced call of a workspace that a current price now covers.

    Calls that already carry a cost keep it: historical costs stay frozen.

    Args:
        db (Session): Active database session; the caller commits.
        workspace_id (str): Workspace whose prices changed.

    Returns:
        int: Number of calls that received a cost.
    """
    candidates = db.scalars(
        select(LlmCall).where(LlmCall.workspace_id == workspace_id, LlmCall.cost_usd.is_(None))
    ).all()
    updated = 0
    for call in candidates:
        # [Consistency] Same matching rules as at write time, so backfilled costs equal live ones
        price = find_price(db, workspace_id, call.provider_id, call.provider_config_id, call.model)
        if price is None:
            continue
        rates = rates_from_price(price)
        call.cost_usd = compute_cost_usd(
            rates,
            UsageCounts(
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                cached_input_tokens=call.cached_input_tokens,
                cache_write_tokens=call.cache_write_tokens,
            ),
        )
        call.pricing_version = rates.version
        updated += 1
    return updated
