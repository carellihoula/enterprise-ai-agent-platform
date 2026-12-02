"""API endpoints letting each workspace define the token prices used for cost accounting.

Prices are never hardcoded: a workspace sets them per provider model, and calls on
models without a price are recorded as unpriced until one is defined. Every endpoint is
scoped to the authenticated workspace.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.models.observability import LlmCall, ModelPrice
from app.services.observability.pricing import (
    backfill_unpriced_calls,
    normalize_model_name,
    normalize_provider_id,
    price_cache,
)

router = APIRouter(prefix="/observability/prices", tags=["Observability"])

# [Sanity Bound] Rejects obvious unit mistakes (per-token instead of per-million prices)
_MAX_PRICE_PER_MTOK = Decimal("100000")

PriceReader = Annotated[
    AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ.value))
]
# [Consistency] Same permission as provider configuration: whoever wires models prices them
PriceWriter = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_WRITE.value))]
DbSession = Annotated[Session, Depends(get_db)]


class ModelPriceItem(BaseModel):
    """Stored price of one provider model."""

    id: str
    provider_id: str
    model: str
    input_per_mtok: float
    output_per_mtok: float
    cache_read_per_mtok: float | None
    cache_write_per_mtok: float | None
    version: int
    updated_at: datetime


class UnpricedModel(BaseModel):
    """Model seen in usage that has no price yet."""

    provider_id: str
    model: str
    calls: int


class PricingOverview(BaseModel):
    """Configured prices plus models that still need one."""

    prices: list[ModelPriceItem]
    unpriced_models: list[UnpricedModel]


class ModelPriceUpsert(BaseModel):
    """Payload creating or updating the price of one provider model."""

    provider_id: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=200)
    input_per_mtok: Decimal = Field(ge=0, le=_MAX_PRICE_PER_MTOK)
    output_per_mtok: Decimal = Field(ge=0, le=_MAX_PRICE_PER_MTOK)
    cache_read_per_mtok: Decimal | None = Field(default=None, ge=0, le=_MAX_PRICE_PER_MTOK)
    cache_write_per_mtok: Decimal | None = Field(default=None, ge=0, le=_MAX_PRICE_PER_MTOK)

    @field_validator("provider_id", "model")
    @classmethod
    def _strip(cls, value: str) -> str:
        """Rejects identifiers made only of whitespace.

        Args:
            value (str): Raw identifier.

        Returns:
            str: Trimmed identifier.

        Raises:
            ValueError: If the identifier is blank.
        """
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class ModelPriceUpsertResponse(BaseModel):
    """Saved price and the number of previously unpriced calls it priced."""

    price: ModelPriceItem
    backfilled_calls: int


def _to_item(price: ModelPrice) -> ModelPriceItem:
    """Serializes a price row.

    Args:
        price (ModelPrice): Stored price.

    Returns:
        ModelPriceItem: API representation.
    """
    return ModelPriceItem(
        id=price.id,
        provider_id=price.provider_id,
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


@router.get("", response_model=PricingOverview, status_code=status.HTTP_200_OK)
def get_pricing(ctx: PriceReader, db: DbSession) -> PricingOverview:
    """Lists the workspace prices and the models used without a price.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.

    Returns:
        PricingOverview: Prices and unpriced models ordered by call volume.
    """
    prices = db.scalars(
        select(ModelPrice)
        .where(ModelPrice.workspace_id == ctx.workspace_id)
        .order_by(ModelPrice.provider_id, ModelPrice.model)
    ).all()
    priced_keys = {(p.provider_id, p.model) for p in prices}

    rows = db.execute(
        select(LlmCall.provider_id, LlmCall.model, func.count(LlmCall.id))
        .where(LlmCall.workspace_id == ctx.workspace_id, LlmCall.cost_usd.is_(None))
        .group_by(LlmCall.provider_id, LlmCall.model)
    ).all()
    unpriced: dict[tuple[str, str], int] = {}
    for provider_id, model, count in rows:
        key = (normalize_provider_id(provider_id), normalize_model_name(model))
        # [Consistency] A price may exist for calls made before it was defined
        if key not in priced_keys:
            unpriced[key] = unpriced.get(key, 0) + int(count)

    return PricingOverview(
        prices=[_to_item(p) for p in prices],
        unpriced_models=[
            UnpricedModel(provider_id=k[0], model=k[1], calls=c)
            for k, c in sorted(unpriced.items(), key=lambda kv: kv[1], reverse=True)
        ],
    )


@router.put("", response_model=ModelPriceUpsertResponse, status_code=status.HTTP_200_OK)
def upsert_price(
    payload: ModelPriceUpsert, ctx: PriceWriter, db: DbSession
) -> ModelPriceUpsertResponse:
    """Creates or updates a model price and prices previously unpriced calls of that model.

    Already-priced calls keep their frozen cost; only the new version applies going forward.

    Args:
        payload (ModelPriceUpsert): Provider, model, and prices per million tokens.
        ctx (AuthContext): Authenticated context with ``agents:write``.
        db (Session): Database session.

    Returns:
        ModelPriceUpsertResponse: Saved price and the number of backfilled calls.
    """
    provider_id = normalize_provider_id(payload.provider_id)
    model = normalize_model_name(payload.model)
    price = db.scalar(
        select(ModelPrice).where(
            ModelPrice.workspace_id == ctx.workspace_id,
            ModelPrice.provider_id == provider_id,
            ModelPrice.model == model,
        )
    )
    if price is None:
        price = ModelPrice(
            workspace_id=ctx.workspace_id, provider_id=provider_id, model=model, version=1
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

    backfilled = backfill_unpriced_calls(db, price)
    record_audit_event(
        db=db,
        action="observability.model_price_upsert",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="model_price",
        resource_id=price.id,
        metadata={"provider_id": provider_id, "model": model, "version": price.version},
    )
    db.commit()
    db.refresh(price)
    price_cache.invalidate_workspace(ctx.workspace_id)
    return ModelPriceUpsertResponse(price=_to_item(price), backfilled_calls=backfilled)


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
        metadata={"provider_id": price.provider_id, "model": price.model},
    )
    db.delete(price)
    db.commit()
    price_cache.invalidate_workspace(ctx.workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
