"""Maps SCIM 2.0 users onto platform accounts, on top of `scim2-models`.

The company directory (Microsoft Entra ID, Okta...) creates accounts when people join, updates
them, and deactivates them when they leave. `scim2-models` handles the protocol: validating
payloads, parsing filters, applying PATCH operations (including each directory's quirks) and
producing SCIM errors. This module keeps what is specific to the platform:

- the account email is the person's primary email (or their userName when it is one), the one
  they sign in with through single sign-on;
- people provisioned by the directory join the organization as members;
- deactivation goes through `deactivate_account`, so a directory removal cuts sessions, API
  keys and running agents exactly like the admin button;
- a DELETE hides the account from the directory but keeps it, deactivated, with its work and
  the audit log.
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from scim2_models import (
    Context,
    Email,
    Error,
    InvalidValueException,
    Meta,
    Name,
    NotFoundException,
    PatchOp,
    SCIMException,
    SearchRequest,
    UniquenessException,
)
from sqlalchemy import func, or_
from sqlalchemy.orm import Query, Session

from app.core.audit import record_audit_event
from app.core.errors import DomainError
from app.core.permissions import WorkspaceRole
from app.models.auth import User as Account
from app.models.auth import WorkspaceMember
from app.services.account_lifecycle import deactivate_account, reactivate_account
from app.services.instance import instance_organization
from app.services.scim_schema import MAX_RESULTS, POLICY
from app.services.scim_schema import User as ScimUser


class ScimRequestError(Exception):
    """A SCIM error ready to be returned to the directory.

    Attributes:
        error (Error): The SCIM Error object.
    """

    def __init__(self, error: Error) -> None:
        super().__init__(error.detail)
        self.error = error

    @classmethod
    def of(cls, exc: SCIMException) -> "ScimRequestError":
        """Wraps a `scim2-models` exception.

        Args:
            exc (SCIMException): The protocol exception.

        Returns:
            ScimRequestError: The error to return.
        """
        return cls(exc.to_error())

    @classmethod
    def invalid(cls, exc: ValidationError) -> "ScimRequestError":
        """Turns a payload validation failure into its SCIM error (invalidValue, invalidPath...).

        Args:
            exc (ValidationError): Validation failure raised by `scim2-models`.

        Returns:
            ScimRequestError: The first error, as SCIM reports one error per response.
        """
        errors = Error.from_validation_errors(exc)
        return cls(errors[0] if errors else InvalidValueException(detail=str(exc)).to_error())


def _valid_email(value: str | None) -> Email | None:
    """Builds a SCIM email, or None for an address SCIM rejects (reserved test domains).

    Args:
        value (str | None): Email address.

    Returns:
        Email | None: The work email, primary.
    """
    try:
        return Email(value=value, type=Email.Type.work, primary=True) if value else None
    except ValidationError:
        return None


def to_resource(account: Account, base_url: str) -> ScimUser:
    """Represents an account as a SCIM User.

    Accounts the directory provisioned return the name and emails it sent; others are
    described from the account itself.

    Args:
        account (Account): The account.
        base_url (str): SCIM base URL, for the resource location.

    Returns:
        ScimUser: The SCIM User.
    """
    profile = account.scim_profile
    if profile is not None:
        name = Name.model_validate(profile["name"]) if profile.get("name") else None
        display_name = profile.get("displayName")
        emails = [Email.model_validate(e) for e in profile.get("emails") or []] or None
    else:
        full_name = account.full_name or ""
        given, _, family = full_name.partition(" ")
        name = (
            Name(formatted=full_name, given_name=given or None, family_name=family or None)
            if full_name
            else None
        )
        display_name = full_name or None
        email = _valid_email(account.email)
        emails = [email] if email else None
    created = account.created_at or datetime.now(UTC)
    return ScimUser(
        id=account.id,
        external_id=account.scim_external_id,
        user_name=account.scim_user_name or account.email,
        name=name,
        display_name=display_name,
        emails=emails,
        active=account.is_active,
        meta=Meta(
            resource_type="User",
            created=created,
            last_modified=created,
            location=f"{base_url}/Users/{account.id}",
        ),
    )


def _account_email(resource: ScimUser, current: str | None) -> str | None:
    """Picks the sign-in email: the primary email, any email, or a userName that is one.

    Args:
        resource (ScimUser): SCIM User.
        current (str | None): The account's current email, kept when nothing better exists.

    Returns:
        str | None: Lower-cased email.
    """
    emails = resource.emails or []
    candidates = [str(e.value) for e in emails if e.primary and e.value]
    candidates += [str(e.value) for e in emails if e.value]
    candidates += [resource.user_name or "", current or ""]
    return next((c.strip().lower() for c in candidates if c and "@" in c), None)


def _full_name(resource: ScimUser) -> str | None:
    """Reads a person's full name from a SCIM User.

    Args:
        resource (ScimUser): SCIM User.

    Returns:
        str | None: The full name, or None when it has none.
    """
    name = resource.name
    if name is not None:
        parts = " ".join(p.strip() for p in (name.given_name, name.family_name) if p)
        if parts:
            return parts
        if name.formatted:
            return name.formatted.strip()
    return resource.display_name.strip() if resource.display_name else None


def _ensure_unique(db: Session, account_id: str | None, email: str, user_name: str) -> None:
    """Refuses an email or userName another account already has.

    Args:
        db (Session): Database session.
        account_id (str | None): Account being written, excluded from the check.
        email (str): Wanted email.
        user_name (str): Wanted userName.

    Raises:
        ScimRequestError: 409 when either is taken.
    """
    query = db.query(Account).filter(
        or_(
            func.lower(Account.email) == email,
            func.lower(Account.scim_user_name) == user_name.lower(),
        )
    )
    if account_id is not None:
        query = query.filter(Account.id != account_id)
    if query.first() is not None:
        raise ScimRequestError.of(
            UniquenessException(detail="Another account already uses this email or userName.")
        )


def _set_active(db: Session, account: Account, active: bool) -> None:
    """Deactivates or reactivates an account as the directory asks.

    Args:
        db (Session): Database session.
        account (Account): The account.
        active (bool): Wanted state.

    Raises:
        ScimRequestError: 400 when deactivating would lock the instance out.
    """
    if active and not account.is_active:
        reactivate_account(
            db, account.id, actor_user_id=None, actor_workspace_id=None, ip_address=None
        )
    elif not active and account.is_active:
        try:
            deactivate_account(
                db, account.id, actor_user_id=None, actor_workspace_id=None, ip_address=None
            )
        except DomainError as exc:
            raise ScimRequestError.of(InvalidValueException(detail=exc.message)) from exc
    db.refresh(account)


def _store(db: Session, account: Account, resource: ScimUser) -> Account:
    """Writes a SCIM User onto an account.

    Args:
        db (Session): Database session.
        account (Account): The account (new or existing).
        resource (ScimUser): Wanted state.

    Returns:
        Account: The updated account.

    Raises:
        ScimRequestError: 400 without any email, 409 when the email or userName is taken.
    """
    email = _account_email(resource, account.email)
    if not email:
        raise ScimRequestError.of(
            InvalidValueException(detail="The user needs an email address to sign in with.")
        )
    user_name = resource.user_name or email
    _ensure_unique(db, account.id, email, user_name)
    account.email = email
    account.scim_user_name = user_name
    account.scim_external_id = resource.external_id
    account.full_name = _full_name(resource)
    ctx = Context.RESOURCE_QUERY_RESPONSE
    account.scim_profile = {
        "name": resource.name.model_dump(scim_ctx=ctx) if resource.name else None,
        "displayName": resource.display_name,
        "emails": [e.model_dump(scim_ctx=ctx) for e in resource.emails or []],
    }
    db.commit()
    if resource.active is not None:
        _set_active(db, account, bool(resource.active))
    return account


def _visible(db: Session) -> "Query[Account]":
    """Accounts the directory can see: the organization's members, but not those it deleted.

    Args:
        db (Session): Database session.

    Returns:
        Query[Account]: The base query; empty without an organization.
    """
    organization = instance_organization(db)
    # [Tenant Boundary] The company's directory manages the company's people, nobody else
    members = db.query(WorkspaceMember.user_id).filter(
        WorkspaceMember.workspace_id == (organization.id if organization else None)
    )
    return db.query(Account).filter(
        Account.scim_deprovisioned_at.is_(None), Account.id.in_(members)
    )


def get_account(db: Session, user_id: str) -> Account:
    """Loads an account by its SCIM id.

    Args:
        db (Session): Database session.
        user_id (str): Account UUID.

    Returns:
        Account: The account.

    Raises:
        ScimRequestError: 404 when it does not exist or the directory deleted it.
    """
    account = _visible(db).filter(Account.id == user_id).first()
    if account is None:
        raise ScimRequestError.of(NotFoundException(detail="User not found."))
    return account


def parse_search(payload: dict[str, Any]) -> SearchRequest[ScimUser]:
    """Validates a search, from query parameters or a POST /.search body.

    Args:
        payload (dict[str, Any]): filter, startIndex, count, attributes, excludedAttributes.

    Returns:
        SearchRequest[ScimUser]: The validated search.

    Raises:
        ScimRequestError: 400 for an invalid filter or parameter.
    """
    try:
        return SearchRequest[ScimUser].model_validate(
            {k: v for k, v in payload.items() if v is not None},
            scim_ctx=Context.SEARCH_REQUEST,
        )
    except ValidationError as exc:
        raise ScimRequestError.invalid(exc) from exc


def search(db: Session, request: SearchRequest[ScimUser]) -> tuple[int, list[Account]]:
    """Lists accounts matching a SCIM search.

    The lookups directories make (``userName eq``, ``externalId eq``) run in the database;
    other filters are evaluated by `scim2-models` on each account.

    Args:
        db (Session): Database session.
        request (SearchRequest[ScimUser]): Validated search.

    Returns:
        tuple[int, list[Account]]: Total matches and the requested page.
    """
    query = _visible(db).order_by(Account.created_at.asc())
    ast = request.filter.ast if request.filter else None
    path = getattr(ast, "attr_path", None)
    key = ".".join(p for p in (getattr(path, "attr", None), getattr(path, "sub_attr", None)) if p)
    value = getattr(ast, "value", None)
    is_eq = str(getattr(getattr(ast, "op", None), "value", "")) == "eq"
    accounts: list[Account]
    if ast is None:
        accounts = query.all()
    elif is_eq and isinstance(value, str) and key.lower() == "externalid":
        accounts = query.filter(Account.scim_external_id == value).all()
    elif is_eq and isinstance(value, str) and key.lower() == "username":
        lowered = value.strip().lower()
        accounts = query.filter(
            or_(
                func.lower(Account.scim_user_name) == lowered,
                (Account.scim_user_name.is_(None)) & (func.lower(Account.email) == lowered),
            )
        ).all()
    else:
        assert request.filter is not None
        accounts = [a for a in query.all() if request.filter.match(to_resource(a, ""))]
    start = max(request.start_index or 1, 1)
    size = MAX_RESULTS if request.count is None else max(0, min(request.count, MAX_RESULTS))
    return len(accounts), accounts[start - 1 : start - 1 + size]


def _validate_user(payload: dict[str, Any], ctx: Context) -> ScimUser:
    """Validates a SCIM User payload, dropping attributes the platform does not keep.

    Args:
        payload (dict[str, Any]): The payload.
        ctx (Context): Creation or replacement request.

    Returns:
        ScimUser: The validated user.

    Raises:
        ScimRequestError: 400 when invalid.
    """
    try:
        return ScimUser.model_validate(payload, scim_ctx=ctx, scim_policy=POLICY)
    except ValidationError as exc:
        raise ScimRequestError.invalid(exc) from exc


def _join_organization(db: Session, organization_id: str, account_id: str) -> None:
    """Makes an account a member of the organization, if it is not one yet.

    Args:
        db (Session): Database session.
        organization_id (str): The organization workspace.
        account_id (str): Account taken over by the directory.
    """
    exists = (
        db.query(WorkspaceMember)
        .filter_by(workspace_id=organization_id, user_id=account_id)
        .first()
    )
    if exists is None:
        db.add(
            WorkspaceMember(
                workspace_id=organization_id, user_id=account_id, role=WorkspaceRole.MEMBER.value
            )
        )


def create_account(db: Session, payload: dict[str, Any]) -> Account:
    """Provisions the account of someone who joins, as a member of the organization.

    An account that already exists with the same email and is not yet managed by the
    directory (or that the directory deleted earlier) is taken over instead of duplicated.

    Args:
        db (Session): Database session.
        payload (dict[str, Any]): SCIM User.

    Returns:
        Account: The provisioned account.

    Raises:
        ScimRequestError: 400 for an invalid user or without an organization, 409 when the
            email or userName belongs to another directory-managed account.
    """
    resource = _validate_user(payload, Context.RESOURCE_CREATION_REQUEST)
    email = _account_email(resource, None)
    if not email:
        raise ScimRequestError.of(
            InvalidValueException(detail="The user needs an email address to sign in with.")
        )
    organization = instance_organization(db)
    if organization is None:
        raise ScimRequestError.of(
            InvalidValueException(detail="Directory provisioning needs a self-hosted organization.")
        )
    existing = db.query(Account).filter(func.lower(Account.email) == email).first()
    if existing is not None and (
        existing.scim_user_name is None or existing.scim_deprovisioned_at is not None
    ):
        existing.scim_deprovisioned_at = None
        _join_organization(db, organization.id, existing.id)
        return _store(db, existing, resource)
    _ensure_unique(db, None, email, resource.user_name or email)
    account = Account(email=email, email_verified=True, is_superadmin=False, auth_provider="oidc")
    db.add(account)
    db.flush()
    db.add(
        WorkspaceMember(
            workspace_id=organization.id, user_id=account.id, role=WorkspaceRole.MEMBER.value
        )
    )
    record_audit_event(
        db=db,
        action="scim.user_create",
        workspace_id=organization.id,
        resource_type="user",
        resource_id=account.id,
        metadata={"email": email},
    )
    return _store(db, account, resource)


def replace_account(db: Session, account: Account, payload: dict[str, Any]) -> Account:
    """Applies a full SCIM User (PUT) to an account.

    Args:
        db (Session): Database session.
        account (Account): The account.
        payload (dict[str, Any]): SCIM User.

    Returns:
        Account: The updated account.

    Raises:
        ScimRequestError: 400 for an invalid user, 409 when the email or userName is taken.
    """
    return _store(db, account, _validate_user(payload, Context.RESOURCE_REPLACEMENT_REQUEST))


def patch_account(db: Session, account: Account, payload: dict[str, Any], base_url: str) -> Account:
    """Applies SCIM PATCH operations to an account.

    `scim2-models` applies the operations to the account's current SCIM representation, then
    the result is written back.

    Args:
        db (Session): Database session.
        account (Account): The account.
        payload (dict[str, Any]): SCIM PatchOp.
        base_url (str): SCIM base URL.

    Returns:
        Account: The updated account.

    Raises:
        ScimRequestError: 400 for an invalid operation, 409 when the email or userName is
            taken.
    """
    try:
        patch = PatchOp[ScimUser].model_validate(
            payload, scim_ctx=Context.RESOURCE_PATCH_REQUEST, scim_policy=POLICY
        )
        resource = to_resource(account, base_url)
        patch.patch(resource, scim_policy=POLICY)
    except ValidationError as exc:
        raise ScimRequestError.invalid(exc) from exc
    except SCIMException as exc:
        raise ScimRequestError.of(exc) from exc
    return _store(db, account, resource)


def deprovision_account(db: Session, account: Account) -> None:
    """Handles a directory DELETE: deactivates the account and hides it from the directory.

    The account, its work and the audit log are kept; an administrator can still reactivate
    it, and the directory can provision the same person again.

    Args:
        db (Session): Database session.
        account (Account): The account.
    """
    _set_active(db, account, False)
    account.scim_deprovisioned_at = datetime.now(UTC)
    db.commit()
