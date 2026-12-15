"""SCIM 2.0 endpoints the company directory calls to provision accounts.

Configure the directory (Microsoft Entra ID, Okta...) with the base URL and token shown in
**Settings > Instance > Directory provisioning**. Only users are provisioned; groups are not.
The protocol itself (validation, filters, PATCH, errors, discovery) comes from `scim2-models`.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from scim2_models import (
    Context,
    ListResponse,
    NotFoundException,
    ResourceType,
    ResponseParameters,
    Schema,
    ServiceProviderConfig,
)
from scim2_models import Error as ScimErrorModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.scim_schema import PROVIDER
from app.services.scim_schema import User as ScimUser
from app.services.scim_tokens import verify_scim_token
from app.services.scim_users import (
    ScimRequestError,
    create_account,
    deprovision_account,
    get_account,
    parse_search,
    patch_account,
    replace_account,
    search,
    to_resource,
)

router = APIRouter(prefix="/scim/v2", tags=["SCIM"])

_MEDIA_TYPE = "application/scim+json"
_READ_ONLY = ["POST", "PUT", "PATCH", "DELETE"]


def _base_url() -> str:
    """Returns the public SCIM base URL, used in resource locations.

    Returns:
        str: The base URL.
    """
    settings = get_settings()
    return f"{settings.frontend_url.rstrip('/')}{settings.api_v1_prefix}/scim/v2"


def _scim(body: dict[str, Any], status_code: int = 200) -> JSONResponse:
    """Sends a SCIM response.

    Args:
        body (dict[str, Any]): Response body.
        status_code (int, optional): HTTP status. Defaults to 200.

    Returns:
        JSONResponse: The response with the SCIM media type.
    """
    return JSONResponse(body, status_code=status_code, media_type=_MEDIA_TYPE)


def _attributes(request: Request) -> ResponseParameters | None:
    """Reads the ``attributes`` and ``excludedAttributes`` query parameters.

    Args:
        request (Request): Incoming request.

    Returns:
        ResponseParameters | None: The requested projection, or None for the default one.

    Raises:
        ScimRequestError: 400 for an unknown attribute.
    """
    params = {
        key: [a.strip() for a in value.split(",") if a.strip()]
        for key in ("attributes", "excludedAttributes")
        if (value := request.query_params.get(key))
    }
    if not params:
        return None
    try:
        return ResponseParameters[ScimUser].model_validate(params)
    except ValidationError as exc:
        raise ScimRequestError.invalid(exc) from exc


def _user_response(resource: ScimUser, request: Request, status_code: int = 200) -> JSONResponse:
    """Sends a SCIM user, projected on the requested attributes.

    Args:
        resource (ScimUser): The user.
        request (Request): Incoming request, for ``attributes``/``excludedAttributes``.
        status_code (int, optional): HTTP status. Defaults to 200.

    Returns:
        JSONResponse: The serialized user.
    """
    body = resource.model_dump(
        scim_ctx=Context.RESOURCE_QUERY_RESPONSE, response_parameters=_attributes(request)
    )
    return _scim(body, status_code)


def scim_error_response(_: Request, exc: Exception) -> JSONResponse:
    """Renders a SCIM error in the format directories expect.

    Args:
        _ (Request): Incoming request.
        exc (Exception): The ScimRequestError raised.

    Returns:
        JSONResponse: SCIM error body with its status.
    """
    assert isinstance(exc, ScimRequestError)
    error: ScimErrorModel = exc.error
    body = error.model_dump(scim_ctx=Context.RESOURCE_QUERY_RESPONSE)
    return _scim(body, int(error.status or 400))


def require_directory(authorization: Annotated[str | None, Header()] = None) -> None:
    """Accepts only the directory holding the instance's SCIM token.

    Args:
        authorization (str | None): ``Authorization: Bearer <token>`` header.

    Raises:
        ScimRequestError: 404 outside a self-hosted install or while provisioning is switched
            off, 401 without a valid token.
    """
    # [Self-Hosted Only] On the SaaS every team shares the instance: one directory must not
    # provision or deactivate accounts that belong to other companies
    settings = get_settings()
    if settings.deployment_mode != "self_hosted" or not settings.scim_enabled:
        raise ScimRequestError(
            ScimErrorModel(status=404, detail="Directory provisioning is not available here.")
        )
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not verify_scim_token(token.strip()):
        raise ScimRequestError(ScimErrorModel(status=401, detail="Invalid or missing SCIM token."))


Directory = Annotated[None, Depends(require_directory)]
Db = Annotated[Session, Depends(get_db)]


async def _body(request: Request) -> dict[str, Any]:
    """Reads a JSON body sent as application/scim+json or application/json.

    Args:
        request (Request): Incoming request.

    Returns:
        dict[str, Any]: The parsed body.

    Raises:
        ScimRequestError: 400 when the body is not a JSON object.
    """
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise ScimRequestError(
            ScimErrorModel(status=400, scim_type="invalidSyntax", detail="Expected a JSON object.")
        )
    return body


def _listing(resources: list[Schema] | list[ResourceType]) -> JSONResponse:
    """Sends discovery resources as a ListResponse.

    Args:
        resources (list[Schema] | list[ResourceType]): Schemas or resource types.

    Returns:
        JSONResponse: The ListResponse.
    """
    model = (
        ListResponse[Schema]
        if resources and isinstance(resources[0], Schema)
        else ListResponse[ResourceType]
    )
    body = model(
        total_results=len(resources),
        start_index=1,
        items_per_page=len(resources),
        resources=resources,
    )
    return _scim(body.model_dump(scim_ctx=Context.SEARCH_RESPONSE))


def _one(resources: list[Schema] | list[ResourceType], resource_id: str) -> JSONResponse:
    """Sends one discovery resource by id.

    Args:
        resources (list[Schema] | list[ResourceType]): Schemas or resource types.
        resource_id (str): The wanted id.

    Returns:
        JSONResponse: The resource.

    Raises:
        ScimRequestError: 404 when no resource has this id.
    """
    found = next((r for r in resources if r.id == resource_id), None)
    if found is None:
        raise ScimRequestError.of(NotFoundException(detail=f"{resource_id} not found."))
    return _scim(found.model_dump(scim_ctx=Context.RESOURCE_QUERY_RESPONSE))


def _schemas() -> list[Schema]:
    """Returns the schemas this server serves, with their locations.

    Returns:
        list[Schema]: The User schema.
    """
    base = _base_url()
    schemas = [s.model_copy(deep=True) for s in PROVIDER.schemas]
    for schema in schemas:
        if schema.meta is not None:
            schema.meta.location = f"{base}/Schemas/{schema.id}"
    return schemas


def _resource_types() -> list[ResourceType]:
    """Returns the resource types this server serves, with their locations.

    Returns:
        list[ResourceType]: The User resource type.
    """
    base = _base_url()
    types = [r.model_copy(deep=True) for r in PROVIDER.resource_types]
    for resource_type in types:
        if resource_type.meta is not None:
            resource_type.meta.location = f"{base}/ResourceTypes/{resource_type.id}"
    return types


@router.get("/ServiceProviderConfig")
def service_provider_config(_: Directory) -> JSONResponse:
    """Describes what this SCIM server supports.

    Args:
        _ (None): Directory authentication.

    Returns:
        JSONResponse: The ServiceProviderConfig resource.
    """
    config: ServiceProviderConfig | None = PROVIDER.config
    assert config is not None
    return _scim(config.model_dump(scim_ctx=Context.RESOURCE_QUERY_RESPONSE))


@router.get("/Schemas")
def list_schemas(_: Directory) -> JSONResponse:
    """Lists the schemas of provisioned resources.

    Args:
        _ (None): Directory authentication.

    Returns:
        JSONResponse: A ListResponse of schemas.
    """
    return _listing(_schemas())


@router.get("/Schemas/{schema_id}")
def read_schema(schema_id: str, _: Directory) -> JSONResponse:
    """Returns one schema.

    Args:
        schema_id (str): Schema URN.
        _ (None): Directory authentication.

    Returns:
        JSONResponse: The schema.
    """
    return _one(_schemas(), schema_id)


@router.get("/ResourceTypes")
def list_resource_types(_: Directory) -> JSONResponse:
    """Lists the provisioned resource types: users only.

    Args:
        _ (None): Directory authentication.

    Returns:
        JSONResponse: A ListResponse of resource types.
    """
    return _listing(_resource_types())


@router.get("/ResourceTypes/{type_id}")
def read_resource_type(type_id: str, _: Directory) -> JSONResponse:
    """Returns one resource type.

    Args:
        type_id (str): Resource type id.
        _ (None): Directory authentication.

    Returns:
        JSONResponse: The resource type.
    """
    return _one(_resource_types(), type_id)


@router.api_route("/ServiceProviderConfig", methods=_READ_ONLY)
@router.api_route("/Schemas", methods=_READ_ONLY)
@router.api_route("/Schemas/{resource_id}", methods=_READ_ONLY)
@router.api_route("/ResourceTypes", methods=_READ_ONLY)
@router.api_route("/ResourceTypes/{resource_id}", methods=_READ_ONLY)
def read_only_endpoint(_: Directory) -> JSONResponse:
    """Refuses writes to the discovery endpoints, which are read-only (RFC 7644 §4).

    Args:
        _ (None): Directory authentication.

    Raises:
        ScimRequestError: Always, 405.
    """
    raise ScimRequestError(ScimErrorModel(status=405, detail="This endpoint is read-only."))


def _list_response(db: Session, payload: dict[str, Any]) -> JSONResponse:
    """Runs a search and sends its page as a SCIM ListResponse.

    Args:
        db (Session): Database session.
        payload (dict[str, Any]): Search parameters.

    Returns:
        JSONResponse: The ListResponse.
    """
    request = parse_search(payload)
    total, accounts = search(db, request)
    base = _base_url()
    body = ListResponse[ScimUser](
        total_results=total,
        start_index=max(request.start_index or 1, 1),
        items_per_page=len(accounts),
        resources=[to_resource(a, base) for a in accounts],
    )
    return _scim(body.model_dump(scim_ctx=Context.SEARCH_RESPONSE, response_parameters=request))


@router.get("/Users")
def list_users(request: Request, _: Directory, db: Db) -> JSONResponse:
    """Lists accounts; directories filter by userName or externalId to find a person.

    Query parameters: ``filter``, ``startIndex``, ``count`` (at most 200), ``attributes``,
    ``excludedAttributes``.

    Args:
        request (Request): Incoming request.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        JSONResponse: A SCIM ListResponse.
    """
    params: dict[str, Any] = dict(request.query_params)
    for key in ("attributes", "excludedAttributes"):
        if key in params:
            params[key] = [a.strip() for a in params[key].split(",") if a.strip()]
    return _list_response(db, params)


@router.post("/.search")
@router.post("/Users/.search")
async def search_users(request: Request, _: Directory, db: Db) -> JSONResponse:
    """Lists accounts from a SearchRequest body (RFC 7644 §3.4.3), at the root or on /Users.

    Users are the only provisioned resource, so both searches return the same results.

    Args:
        request (Request): Incoming request with the SearchRequest.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        JSONResponse: A SCIM ListResponse.
    """
    body = await _body(request)
    return _list_response(db, {k: v for k, v in body.items() if k != "schemas"})


@router.post("/Users")
async def create(request: Request, _: Directory, db: Db) -> JSONResponse:
    """Provisions the account of someone who joins.

    Args:
        request (Request): Incoming request with the SCIM User.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        JSONResponse: The created User, status 201.
    """
    account = create_account(db, await _body(request))
    return _user_response(to_resource(account, _base_url()), request, 201)


@router.get("/Users/{user_id}")
def read(user_id: str, request: Request, _: Directory, db: Db) -> JSONResponse:
    """Returns one account.

    Args:
        user_id (str): Account UUID.
        request (Request): Incoming request.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        JSONResponse: The SCIM User.
    """
    return _user_response(to_resource(get_account(db, user_id), _base_url()), request)


@router.put("/Users/{user_id}")
async def replace(user_id: str, request: Request, _: Directory, db: Db) -> JSONResponse:
    """Replaces an account's attributes.

    Args:
        user_id (str): Account UUID.
        request (Request): Incoming request with the SCIM User.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        JSONResponse: The updated User.
    """
    account = replace_account(db, get_account(db, user_id), await _body(request))
    return _user_response(to_resource(account, _base_url()), request)


@router.patch("/Users/{user_id}")
async def patch(user_id: str, request: Request, _: Directory, db: Db) -> JSONResponse:
    """Changes some attributes; ``active: false`` deactivates the account.

    Args:
        user_id (str): Account UUID.
        request (Request): Incoming request with a SCIM PatchOp.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        JSONResponse: The updated User.
    """
    base = _base_url()
    account = patch_account(db, get_account(db, user_id), await _body(request), base)
    return _user_response(to_resource(account, base), request)


@router.delete("/Users/{user_id}", status_code=204)
def remove(user_id: str, _: Directory, db: Db) -> Response:
    """Deactivates the account of someone removed from the directory.

    The account is kept, deactivated, so their work and the audit log survive; an administrator
    can still reactivate it. The directory no longer sees it.

    Args:
        user_id (str): Account UUID.
        _ (None): Directory authentication.
        db (Session): Database session.

    Returns:
        Response: Empty response, status 204.
    """
    deprovision_account(db, get_account(db, user_id))
    return Response(status_code=204)


@router.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def unknown_endpoint(path: str, _: Directory) -> JSONResponse:
    """Answers unknown SCIM addresses with a SCIM error, as directories expect.

    Args:
        path (str): The unknown path.
        _ (None): Directory authentication.

    Raises:
        ScimRequestError: Always, 404.
    """
    raise ScimRequestError.of(NotFoundException(detail=f"/{path} is not a SCIM endpoint."))
