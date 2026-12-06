"""Instance administration: health, enterprise sign-in, email server and accounts.

Reserved to instance administrators (the account created at first setup, or any account
flagged as platform administrator). Workspace owners manage their workspace; these settings
apply to the whole instance.
"""

import secrets
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, get_auth_context, hash_token
from app.core.cache import auth_cache
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import DomainError
from app.models.auth import User
from app.services.email_service import send_email
from app.services.instance import oidc_redirect_uri
from app.services.instance_settings import (
    SMTP_SECTION,
    SSO_SECTION,
    masked,
    save_section,
    smtp_config,
    sso_config,
)
from app.services.instance_status import (
    ComponentStatus,
    app_version,
    cache_status,
    database_status,
    storage_status,
)

router = APIRouter(prefix="/admin/instance", tags=["Instance Administration"])

_RESET_LINK_TTL_SECONDS = 86400


def require_instance_admin(
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
) -> AuthContext:
    """Allows only instance administrators.

    Args:
        ctx (AuthContext): Caller.

    Returns:
        AuthContext: The caller, when allowed.

    Raises:
        DomainError: 403 for anyone else.
    """
    if not ctx.is_superadmin:
        raise DomainError("Only instance administrators can do this.", status_code=403)
    return ctx


AdminContext = Annotated[AuthContext, Depends(require_instance_admin)]


class ComponentDto(BaseModel):
    """State of one component."""

    ok: bool
    detail: str


class InstanceStatusResponse(BaseModel):
    """Health and configuration overview of the instance."""

    version: str
    deployment_mode: str
    public_url: str
    database: ComponentDto
    cache: ComponentDto
    storage: ComponentDto
    email: ComponentDto
    sso: ComponentDto
    users: int


class SsoSettings(BaseModel):
    """Enterprise sign-in settings, secret masked."""

    enabled: bool = False
    issuer_url: str = Field(default="", max_length=500)
    client_id: str = Field(default="", max_length=300)
    client_secret: str = Field(default="", max_length=1000)
    button_label: str = Field(default="Single sign-on", max_length=60)
    allowed_domains: list[str] = Field(default_factory=list, max_length=50)


class SsoSettingsResponse(SsoSettings):
    """Saved settings plus what the administrator must register at the provider."""

    redirect_uri: str
    source: str


class SmtpSettings(BaseModel):
    """Email server settings, password masked."""

    enabled: bool = False
    host: str = Field(default="", max_length=255)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = Field(default="", max_length=255)
    password: str = Field(default="", max_length=1000)
    from_address: str = Field(default="", max_length=255)
    use_tls: bool = True


class SmtpSettingsResponse(SmtpSettings):
    """Saved settings and where they come from."""

    source: str


class CheckResult(BaseModel):
    """Outcome of a connection test."""

    ok: bool
    message: str


class InstanceUser(BaseModel):
    """An account of the instance."""

    id: str
    email: str
    full_name: str | None
    is_admin: bool
    is_active: bool
    auth_provider: str
    last_login_at: datetime | None


class ResetLinkResponse(BaseModel):
    """Password reset link to hand over to the person."""

    url: str
    expires_in_hours: int


def _dto(status: ComponentStatus) -> ComponentDto:
    return ComponentDto(ok=status.ok, detail=status.detail)


@router.get("/status", response_model=InstanceStatusResponse)
def get_status(
    ctx: AdminContext, db: Annotated[Session, Depends(get_db)]
) -> InstanceStatusResponse:
    """Reports the health of the database, cache and storage, and what is configured.

    Args:
        ctx (AuthContext): Instance administrator.
        db (Session): Database session.

    Returns:
        InstanceStatusResponse: Overview of the instance.
    """
    settings = get_settings()
    smtp, sso = smtp_config(), sso_config()
    return InstanceStatusResponse(
        version=app_version(),
        deployment_mode=settings.deployment_mode,
        public_url=settings.frontend_url,
        database=_dto(database_status(db)),
        cache=_dto(cache_status()),
        storage=_dto(storage_status()),
        email=ComponentDto(
            ok=smtp.ready,
            detail=f"{smtp.host}:{smtp.port}"
            if smtp.ready
            else "Not configured: share links by hand",
        ),
        sso=ComponentDto(
            ok=sso.ready,
            detail=sso.issuer_url if sso.ready else "Not configured: email and password only",
        ),
        users=db.query(User.id).count(),
    )


@router.get("/sso", response_model=SsoSettingsResponse)
def get_sso(ctx: AdminContext) -> SsoSettingsResponse:
    """Returns the enterprise sign-in settings, secret masked.

    Args:
        ctx (AuthContext): Instance administrator.

    Returns:
        SsoSettingsResponse: Settings and the callback URL to register at the provider.
    """
    sso = sso_config()
    return SsoSettingsResponse(
        enabled=sso.enabled,
        issuer_url=sso.issuer_url,
        client_id=sso.client_id,
        client_secret=masked(sso.client_secret),
        button_label=sso.button_label,
        allowed_domains=list(sso.allowed_domains),
        redirect_uri=oidc_redirect_uri(),
        source=sso.source,
    )


@router.put("/sso", response_model=SsoSettingsResponse)
def update_sso(
    payload: SsoSettings, ctx: AdminContext, db: Annotated[Session, Depends(get_db)]
) -> SsoSettingsResponse:
    """Saves the enterprise sign-in settings.

    Args:
        payload (SsoSettings): New settings; a masked secret keeps the stored one.
        ctx (AuthContext): Instance administrator.
        db (Session): Database session, for the audit log.

    Returns:
        SsoSettingsResponse: Saved settings.

    Raises:
        DomainError: 422 when enabling without an HTTPS issuer URL or a client ID.
    """
    issuer = payload.issuer_url.strip().rstrip("/")
    if payload.enabled and (not issuer.startswith("https://") or not payload.client_id.strip()):
        raise DomainError(
            "Single sign-on needs an https:// issuer URL and a client ID.", status_code=422
        )
    domains = sorted({d.strip().lower().lstrip("@") for d in payload.allowed_domains if d.strip()})
    save_section(
        SSO_SECTION,
        {**payload.model_dump(), "issuer_url": issuer, "allowed_domains": domains},
        ("client_secret",),
        ctx.user_id,
    )
    record_audit_event(
        db=db,
        action="instance.sso_update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="instance",
        metadata={"enabled": payload.enabled, "issuer_url": issuer},
        commit=True,
    )
    return get_sso(ctx)


@router.post("/sso/test", response_model=CheckResult)
async def test_sso(ctx: AdminContext) -> CheckResult:
    """Checks that the identity provider's discovery document can be read.

    Args:
        ctx (AuthContext): Instance administrator.

    Returns:
        CheckResult: Whether the provider answered with a usable configuration.
    """
    sso = sso_config()
    if not sso.issuer_url:
        return CheckResult(ok=False, message="Save an issuer URL first.")
    url = f"{sso.issuer_url.rstrip('/')}/.well-known/openid-configuration"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            metadata = response.json()
    except Exception as exc:
        return CheckResult(ok=False, message=f"Could not read {url}: {exc}")
    missing = [k for k in ("authorization_endpoint", "token_endpoint") if not metadata.get(k)]
    if missing:
        return CheckResult(ok=False, message=f"The provider document lacks {', '.join(missing)}.")
    return CheckResult(ok=True, message=f"Provider reachable: {metadata.get('issuer', url)}")


@router.get("/smtp", response_model=SmtpSettingsResponse)
def get_smtp(ctx: AdminContext) -> SmtpSettingsResponse:
    """Returns the email server settings, password masked.

    Args:
        ctx (AuthContext): Instance administrator.

    Returns:
        SmtpSettingsResponse: Settings and where they come from.
    """
    smtp = smtp_config()
    return SmtpSettingsResponse(
        enabled=smtp.enabled,
        host=smtp.host,
        port=smtp.port,
        username=smtp.username,
        password=masked(smtp.password),
        from_address=smtp.from_address,
        use_tls=smtp.use_tls,
        source=smtp.source,
    )


@router.put("/smtp", response_model=SmtpSettingsResponse)
def update_smtp(
    payload: SmtpSettings, ctx: AdminContext, db: Annotated[Session, Depends(get_db)]
) -> SmtpSettingsResponse:
    """Saves the email server settings.

    Args:
        payload (SmtpSettings): New settings; a masked password keeps the stored one.
        ctx (AuthContext): Instance administrator.
        db (Session): Database session, for the audit log.

    Returns:
        SmtpSettingsResponse: Saved settings.

    Raises:
        DomainError: 422 when enabling without a host or a sender address.
    """
    if payload.enabled and (not payload.host.strip() or "@" not in payload.from_address):
        raise DomainError("The email server needs a host and a sender address.", status_code=422)
    save_section(SMTP_SECTION, payload.model_dump(), ("password",), ctx.user_id)
    record_audit_event(
        db=db,
        action="instance.smtp_update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="instance",
        metadata={"enabled": payload.enabled, "host": payload.host},
        commit=True,
    )
    return get_smtp(ctx)


@router.post("/smtp/test", response_model=CheckResult)
def test_smtp(ctx: AdminContext, db: Annotated[Session, Depends(get_db)]) -> CheckResult:
    """Sends a test email to the administrator.

    Args:
        ctx (AuthContext): Instance administrator.
        db (Session): Database session.

    Returns:
        CheckResult: Whether the server accepted the email.
    """
    admin = db.get(User, ctx.user_id)
    if admin is None:
        return CheckResult(ok=False, message="Your account was not found.")
    if not smtp_config().ready:
        return CheckResult(ok=False, message="Enable and save the email server first.")
    sent = send_email(
        to_email=admin.email,
        subject="Test email from your AI platform",
        text_body="Your email server is configured correctly.",
    )
    if not sent:
        return CheckResult(
            ok=False, message="The server refused the email. Check the backend logs."
        )
    return CheckResult(ok=True, message=f"Test email sent to {admin.email}.")


@router.get("/users", response_model=list[InstanceUser])
def list_users(ctx: AdminContext, db: Annotated[Session, Depends(get_db)]) -> list[InstanceUser]:
    """Lists every account of the instance.

    Args:
        ctx (AuthContext): Instance administrator.
        db (Session): Database session.

    Returns:
        list[InstanceUser]: Accounts, most recent first.
    """
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        InstanceUser(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_admin=user.is_superadmin,
            is_active=user.is_active,
            auth_provider=user.auth_provider,
            last_login_at=user.last_login_at,
        )
        for user in users
    ]


@router.post("/users/{user_id}/password-reset-link", response_model=ResetLinkResponse)
def create_reset_link(
    user_id: str, request: Request, ctx: AdminContext, db: Annotated[Session, Depends(get_db)]
) -> ResetLinkResponse:
    """Creates a password reset link for a person, to hand over without an email server.

    Args:
        user_id (str): Account to reset.
        request (Request): Incoming request, for the audit log.
        ctx (AuthContext): Instance administrator.
        db (Session): Database session.

    Returns:
        ResetLinkResponse: Single-use link, valid 24 hours.

    Raises:
        DomainError: 404 for an unknown account, 400 for a single sign-on account.
    """
    user = db.get(User, user_id)
    if user is None:
        raise DomainError("Account not found.", status_code=404)
    if user.auth_provider != "local":
        raise DomainError(
            "This person signs in with single sign-on: no password to reset.", status_code=400
        )
    raw_token = f"rst_{secrets.token_urlsafe(32)}"
    auth_cache.set_json(
        f"pw_reset:{hash_token(raw_token)}",
        {"user_id": user.id},
        ttl_seconds=_RESET_LINK_TTL_SECONDS,
    )
    record_audit_event(
        db=db,
        action="instance.password_reset_link",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
        commit=True,
    )
    base = get_settings().frontend_url.rstrip("/")
    return ResetLinkResponse(
        url=f"{base}/?reset_token={raw_token}", expires_in_hours=_RESET_LINK_TTL_SECONDS // 3600
    )
