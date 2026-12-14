"""API endpoints letting each workspace define the token prices used for cost accounting.

Prices are never hardcoded: a workspace sets them per model of a configured provider (keyed
by the provider configuration UUID, so renaming a provider never breaks a price), or per
provider identifier for providers used through environment keys. Calls on models without a
price are recorded as unpriced until one is defined. Every endpoint is scoped to the
authenticated workspace.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.models.entities import WorkspaceProviderConfig
from app.models.observability import LlmCall, ModelPrice
from app.services.observability.pricing import (
    backfill_unpriced_calls,
    find_price,
    normalize_model_name,
    normalize_provider_id,
    price_cache,
)
from app.services.observability.providers import provider_display_name

router = APIRouter(prefix="/observability/prices", tags=["Observability"])

# [Sanity Bound] Rejects obvious unit mistakes (per-token instead of per-million prices)
_MAX_PRICE_PER_MTOK = Decimal("100000")

PriceReader = Annotated[
    AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ.value))
]
# [Consistency] Same permission as provider configuration: whoever wires models prices them
PriceWriter = Annotated[AuthContext, Depends(require_permission(Permission.MODELS_MANAGE.value))]
DbSession = Annotated[Session, Depends(get_db)]


class ProviderOption(BaseModel):
    """Configured provider offered by the price form."""

    config_id: str
    provider_id: str
    name: str
    models: list[str]


class ModelPriceItem(BaseModel):
    """Stored price of one provider model."""

    id: str
    provider_config_id: str | None
    provider_id: str
    provider_name: str
    model: str
    input_per_mtok: float
    output_per_mtok: float
    cache_read_per_mtok: float | None
    cache_write_per_mtok: float | None
    version: int
    updated_at: datetime


class UnpricedModel(BaseModel):
    """Model seen in usage that has no price yet."""

    provider_config_id: str | None
    provider_id: str
    provider_name: str
    model: str
    calls: int
    can_price: bool = Field(
        description="False for calls on deleted custom providers, which no price can match"
    )


class PricingOverview(BaseModel):
    """Configured providers, prices, and models that still need a price."""

    providers: list[ProviderOption]
    prices: list[ModelPriceItem]
    unpriced_models: list[UnpricedModel]


class ModelPriceUpsert(BaseModel):
    """Payload creating or updating the price of one provider model.

    Exactly one of ``provider_config_id`` (configured provider) or ``provider_id``
    (provider used through environment keys) identifies the provider.
    """

    provider_config_id: str | None = Field(default=None, max_length=36)
    provider_id: str | None = Field(default=None, max_length=100)
    model: str = Field(min_length=1, max_length=200)
    input_per_mtok: Decimal = Field(ge=0, le=_MAX_PRICE_PER_MTOK)
    output_per_mtok: Decimal = Field(ge=0, le=_MAX_PRICE_PER_MTOK)
    cache_read_per_mtok: Decimal | None = Field(default=None, ge=0, le=_MAX_PRICE_PER_MTOK)
    cache_write_per_mtok: Decimal | None = Field(default=None, ge=0, le=_MAX_PRICE_PER_MTOK)


class ModelPriceUpsertResponse(BaseModel):
    """Saved price and the number of previously unpriced calls it priced."""

    price: ModelPriceItem
    backfilled_calls: int


def _load_configs(db: Session, workspace_id: str) -> dict[str, WorkspaceProviderConfig]:
    """Loads the workspace provider configurations keyed by UUID.

    Args:
        db (Session): Database session.
        workspace_id (str): Authenticated workspace UUID.

    Returns:
        dict[str, WorkspaceProviderConfig]: Configurations by id.
    """
    configs = db.scalars(
        select(WorkspaceProviderConfig).where(WorkspaceProviderConfig.workspace_id == workspace_id)
    ).all()
    return {c.id: c for c in configs}


def _to_item(price: ModelPrice, configs: dict[str, WorkspaceProviderConfig]) -> ModelPriceItem:
    """Serializes a price row with the provider's current display name.

    Args:
        price (ModelPrice): Stored price.
        configs (dict[str, WorkspaceProviderConfig]): Workspace configurations by id.

    Returns:
        ModelPriceItem: API representation.
    """
    config = configs.get(price.provider_config_id or "")
    return ModelPriceItem(
        id=price.id,
        provider_config_id=price.provider_config_id,
        provider_id=price.provider_id,
        provider_name=provider_display_name(config) if config else price.provider_id,
        model=price.model,
        input_per_mtok=float(price.input_per_mtok),
        output_per_mtok=float(price.output_per_mtok),
        cache_read_per_mtok=(
            float(price.cache_read_per_mtok) if price.cache_read_per_mtok is not None else None
        ),
        cache_write_per_mtok=(
            float(price.cache_write_per_mtok) if price.cache_write_per_mtok is not None else None
        ),
        version=price.version,
        updated_at=price.updated_at,
    )


def _unpriced_models(
    db: Session, workspace_id: str, configs: dict[str, WorkspaceProviderConfig]
) -> list[UnpricedModel]:
    """Groups unpriced calls by provider configuration and model.

    Args:
        db (Session): Database session.
        workspace_id (str): Authenticated workspace UUID.
        configs (dict[str, WorkspaceProviderConfig]): Workspace configurations by id.

    Returns:
        list[UnpricedModel]: Unpriced models ordered by call volume.
    """
    rows = db.execute(
        select(
            LlmCall.provider_config_id,
            LlmCall.provider_id,
            LlmCall.provider_name,
            LlmCall.model,
            func.count(LlmCall.id),
        )
        .where(LlmCall.workspace_id == workspace_id, LlmCall.cost_usd.is_(None))
        .group_by(
            LlmCall.provider_config_id, LlmCall.provider_id, LlmCall.provider_name, LlmCall.model
        )
    ).all()
    groups: dict[tuple[str | None, str, str], UnpricedModel] = {}
    for config_id, provider_id, provider_name, model, count in rows:
        provider = normalize_provider_id(provider_id)
        name = normalize_model_name(model)
        config = configs.get(config_id or "")
        # [Deleted Config] Calls keep their config id; without it, they price like env calls
        effective_config_id = config.id if config else None
        key = (effective_config_id, provider, name)
        if key in groups:
            groups[key].calls += int(count)
            continue
        # [Consistency] A price may exist for calls made before it was defined
        if find_price(db, workspace_id, provider, effective_config_id, name) is not None:
            continue
        groups[key] = UnpricedModel(
            provider_config_id=effective_config_id,
            provider_id=provider,
            provider_name=(
                provider_display_name(config) if config else (provider_name or provider)
            ),
            model=name,
            calls=int(count),
            can_price=config is not None or provider != "custom",
        )
    return sorted(groups.values(), key=lambda m: m.calls, reverse=True)


@router.get("", response_model=PricingOverview, status_code=status.HTTP_200_OK)
def get_pricing(ctx: PriceReader, db: DbSession) -> PricingOverview:
    """Lists configured providers, workspace prices, and models used without a price.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.

    Returns:
        PricingOverview: Providers for the form, prices, and unpriced models.
    """
    configs = _load_configs(db, ctx.workspace_id)
    providers = sorted(
        (
            ProviderOption(
                config_id=c.id,
                provider_id=c.provider_id,
                name=provider_display_name(c),
                models=sorted({normalize_model_name(m) for m in (c.models or []) if m.strip()}),
            )
            for c in configs.values()
        ),
        key=lambda p: p.name.lower(),
    )
    prices = db.scalars(
        select(ModelPrice)
        .where(ModelPrice.workspace_id == ctx.workspace_id)
        .order_by(ModelPrice.provider_id, ModelPrice.model)
    ).all()
    return PricingOverview(
        providers=providers,
        prices=[_to_item(p, configs) for p in prices],
        unpriced_models=_unpriced_models(db, ctx.workspace_id, configs),
    )


@router.put("", response_model=ModelPriceUpsertResponse, status_code=status.HTTP_200_OK)
def upsert_price(
    payload: ModelPriceUpsert, ctx: PriceWriter, db: DbSession
) -> ModelPriceUpsertResponse:
    """Creates or updates a model price and prices previously unpriced calls it now covers.

    Already-priced calls keep their frozen cost; only the new version applies going forward.

    Args:
        payload (ModelPriceUpsert): Provider, model, and prices per million tokens.
        ctx (AuthContext): Authenticated context with ``agents:write``.
        db (Session): Database session.

    Returns:
        ModelPriceUpsertResponse: Saved price and the number of backfilled calls.

    Raises:
        DomainError: If the provider is missing, ambiguous, unknown, or a bare custom provider.
    """
    model = normalize_model_name(payload.model)
    if not model:
        raise DomainError("Model is required.", error_code="INVALID_PRICE")
    configs = _load_configs(db, ctx.workspace_id)

    if payload.provider_config_id:
        config = configs.get(payload.provider_config_id)
        if config is None:
            raise DomainError("Provider not found.", error_code="NOT_FOUND", status_code=404)
        config_id: str | None = config.id
        provider_id = normalize_provider_id(config.provider_id)
        lookup = ModelPrice.provider_config_id == config.id
    else:
        provider_id = normalize_provider_id(payload.provider_id or "")
        if not provider_id:
            raise DomainError("Choose a provider.", error_code="INVALID_PRICE")
        if provider_id == "custom":
            # [Ambiguity] Custom models are only comparable within one configuration
            raise DomainError(
                "Custom providers are priced through their configuration.",
                error_code="INVALID_PRICE",
            )
        config_id = None
        lookup = (ModelPrice.provider_config_id.is_(None)) & (ModelPrice.provider_id == provider_id)

    price = db.scalar(
        select(ModelPrice).where(
            ModelPrice.workspace_id == ctx.workspace_id, lookup, ModelPrice.model == model
        )
    )
    if price is None:
        price = ModelPrice(
            workspace_id=ctx.workspace_id,
            provider_config_id=config_id,
            provider_id=provider_id,
            model=model,
            version=1,
        )
        db.add(price)
    else:
        price.version += 1
    price.input_per_mtok = payload.input_per_mtok
    price.output_per_mtok = payload.output_per_mtok
    price.cache_read_per_mtok = payload.cache_read_per_mtok
    price.cache_write_per_mtok = payload.cache_write_per_mtok
    price.updated_by = ctx.user_id
    db.flush()

    backfilled = backfill_unpriced_calls(db, ctx.workspace_id)
    record_audit_event(
        db=db,
        action="observability.model_price_upsert",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="model_price",
        resource_id=price.id,
        metadata={
            "provider_config_id": config_id,
            "provider_id": provider_id,
            "model": model,
            "version": price.version,
        },
    )
    db.commit()
    db.refresh(price)
    price_cache.invalidate_workspace(ctx.workspace_id)
    return ModelPriceUpsertResponse(price=_to_item(price, configs), backfilled_calls=backfilled)


@router.delete("/{price_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_price(price_id: str, ctx: PriceWriter, db: DbSession) -> Response:
    """Deletes a model price; future calls on that model become unpriced again.

    Args:
        price_id (str): Price UUID.
        ctx (AuthContext): Authenticated context with ``agents:write``.
        db (Session): Database session.

    Returns:
        Response: Empty 204 response.

    Raises:
        DomainError: If the price does not exist in this workspace.
    """
    price = db.scalar(
        select(ModelPrice).where(
            ModelPrice.id == price_id, ModelPrice.workspace_id == ctx.workspace_id
        )
    )
    if price is None:
        raise DomainError("Price not found.", error_code="NOT_FOUND", status_code=404)
    record_audit_event(
        db=db,
        action="observability.model_price_delete",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="model_price",
        resource_id=price.id,
        metadata={
            "provider_config_id": price.provider_config_id,
            "provider_id": price.provider_id,
            "model": price.model,
        },
    )
    db.delete(price)
    db.commit()
    price_cache.invalidate_workspace(ctx.workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
