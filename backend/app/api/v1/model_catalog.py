"""Model catalog endpoints: name suggestions and known details of a model."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.auth import AuthContext, require_permission
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.services.model_catalog import (
    CatalogInfo,
    CatalogModel,
    catalog_info,
    find_model,
    suggest_models,
)

router = APIRouter(prefix="/models/catalog", tags=["Models"])
Reader = Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ.value))]


class CatalogResponse(BaseModel):
    """Suggested models of one provider.

    Attributes:
        info (CatalogInfo): Where the catalog comes from.
        models (list[CatalogModel]): Suggestions, current models first.
    """

    info: CatalogInfo
    models: list[CatalogModel]


@router.get("", response_model=CatalogResponse)
def list_catalog_models(
    _ctx: Reader,
    provider_id: Annotated[str, Query(min_length=1, max_length=64)],
    mode: Annotated[Literal["chat", "embedding"], Query()] = "chat",
) -> CatalogResponse:
    """Lists the known models of a provider, to suggest names while typing.

    Args:
        _ctx (AuthContext): Authenticated workspace member.
        provider_id (str): Provider identifier.
        mode (str): ``chat`` or ``embedding``.

    Returns:
        CatalogResponse: The suggestions and the catalog's origin.
    """
    return CatalogResponse(info=catalog_info(), models=suggest_models(provider_id, mode))


@router.get("/model", response_model=CatalogModel)
def get_catalog_model(
    _ctx: Reader,
    provider_id: Annotated[str, Query(min_length=1, max_length=64)],
    model: Annotated[str, Query(min_length=1, max_length=256)],
) -> CatalogModel:
    """Returns what the catalog knows about one model, such as its list prices.

    Args:
        _ctx (AuthContext): Authenticated workspace member.
        provider_id (str): Provider identifier.
        model (str): Model name.

    Returns:
        CatalogModel: The catalog entry.

    Raises:
        DomainError: 404 when the catalog does not know the model.
    """
    entry = find_model(provider_id, model)
    if entry is None:
        raise DomainError("This model is not in the catalog.", status_code=404)
    return entry
