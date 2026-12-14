"""Authentication endpoints for signup, login, token rotation, logout, and session inspection."""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Cookie, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import (
    REFRESH_COOKIE_NAME,
    AuthContext,
    create_access_token,
    get_auth_context,
    hash_password,
    hash_token,
    issue_refresh_token,
    revoke_refresh_token_family,
    rotate_refresh_token,
    verify_password,
)
from app.core.cache import auth_cache
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import WorkspaceRole
from app.core.rate_limit import limiter
from app.models.auth import (
    RefreshToken,
    User,
    Workspace,
    WorkspaceInvitation,
    WorkspaceMember,
)
from app.models.entities import (
    Agent,
    AgentMemory,
    ChatAttachment,
    ConversationSession,
    McpServer,
)
from app.services.admin_rights import is_instance_admin
from app.services.email_service import send_password_reset_email, send_verification_email
from app.services.instance import instance_needs_setup, instance_organization, oidc_redirect_uri
from app.services.instance_settings import sso_config
from app.services.workspace_policy import ensure_collaborative_workspace

router = APIRouter(prefix="/auth", tags=["Authentication"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    """Payload for registering a new user account."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)
    workspace_name: str | None = Field(default=None, max_length=120)
    plan_tier: str | None = Field(default=None, max_length=32)
    invitation_token: str | None = Field(default=None)


class LoginRequest(BaseModel):
    """Payload for email/password authentication."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Optional JSON body fallback for non-browser refresh token rotation."""

    refresh_token: str | None = Field(default=None)


class WorkspaceSummary(BaseModel):
    """Public workspace membership summary returned on login/me."""

    id: str
    name: str
    slug: str
    plan_tier: str
    role: str


class UserSummary(BaseModel):
    """Public authenticated user profile."""

    id: str
    email: str
    full_name: str | None = None
    is_superadmin: bool
    is_instance_admin: bool = Field(
        default=False,
        description="Operator, or owner/admin of the self-hosted organization: sees Settings > Instance.",
    )
    auth_provider: str
    has_password: bool = False


class UpdateProfileRequest(BaseModel):
    """Payload for updating the current user's profile details."""

    full_name: str | None = Field(default=None, max_length=150)


class ChangePasswordRequest(BaseModel):
    """Payload for changing or setting the current user's password."""

    current_password: str | None = Field(default=None)
    new_password: str = Field(..., min_length=8, max_length=128)


class AuthTokenResponse(BaseModel):
    """Response returned after successful registration, login, or token refresh."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary
    active_workspace_id: str
    workspaces: list[WorkspaceSummary]


class AuthMeResponse(BaseModel):
    """Response describing the current authenticated context and permissions."""

    user: UserSummary
    active_workspace_id: str
    active_role: str
    permissions: list[str]
    workspaces: list[WorkspaceSummary]


class BootstrapStatusResponse(BaseModel):
    """Public instance bootstrap status for self-hosted setup detection.

    Attributes:
        sso_label (str | None): Label of the enterprise sign-in button, None when not ready.
        social_providers (list[str]): Social sign-in providers that are configured.
    """

    needs_setup: bool
    deployment_mode: str
    auth_mode: str
    allow_public_signup: bool
    sso_label: str | None = None
    social_providers: list[str] = Field(default_factory=list)


class ForgotPasswordRequest(BaseModel):
    """Payload to request a password reset token."""

    email: str = Field(..., min_length=3, max_length=255)


class ForgotPasswordResponse(BaseModel):
    """Response after requesting a password reset."""

    message: str


class RegisterResponse(BaseModel):
    """Response returned after local registration when email verification is required."""

    verification_required: bool = True
    email: str
    message: str


class VerifyEmailRequest(BaseModel):
    """Payload to verify a newly registered user's email address."""

    token: str = Field(..., min_length=8)


class InvitationPreviewResponse(BaseModel):
    """Public preview of a pending workspace invitation for pre-filling the signup form."""

    workspace_name: str
    email: str
    role: str


class ResetPasswordRequest(BaseModel):
    """Payload to complete a password reset using a valid token."""

    token: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=128)


class OidcDiscoverRequest(BaseModel):
    """Payload to check whether OIDC/SSO is configured for a provider or email domain."""

    email: str | None = Field(default=None)
    provider: str | None = Field(default=None)


class OidcDiscoverResponse(BaseModel):
    """Discovery response indicating whether OIDC SSO can be initiated."""

    configured: bool
    provider_label: str
    authorize_url: str | None = None
    message: str | None = None


def _client_ip(request: Request) -> str | None:
    """Extracts the client IP address from forwarded headers or socket peer."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host[:64] if request.client else None


def _normalize_email(raw_email: str) -> str:
    """Validates and normalizes an email address to lowercase."""
    cleaned = raw_email.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise DomainError("Invalid email address format.", status_code=400)
    return cleaned


def _slugify(name: str) -> str:
    """Generates a unique URL-safe slug for a workspace."""
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:40]}-{uuid.uuid4().hex[:8]}"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    """Attaches the rotating refresh token as an HttpOnly cookie."""
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/",
    )


def _list_user_workspaces(db: Session, user_id: str) -> list[WorkspaceSummary]:
    """Queries all workspaces a user belongs to, ordered by join/creation time."""
    rows = (
        db.query(Workspace, WorkspaceMember)
        .join(WorkspaceMember, Workspace.id == WorkspaceMember.workspace_id)
        .filter(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at.asc())
        .all()
    )
    return [
        WorkspaceSummary(
            id=ws.id,
            name=ws.name,
            slug=ws.slug,
            plan_tier=ws.plan_tier,
            role=mem.role,
        )
        for ws, mem in rows
    ]


def _backfill_legacy_records(db: Session, workspace_id: str, user_id: str) -> None:
    """Assigns pre-auth orphaned rows to the initial admin's default workspace."""
    for ws_model in (Agent, McpServer):
        (
            db.query(ws_model)
            .filter(ws_model.workspace_id.is_(None))
            .update(
                {"workspace_id": workspace_id, "created_by": user_id}, synchronize_session=False
            )
        )
    for user_model in (ConversationSession, AgentMemory, ChatAttachment):
        (
            db.query(user_model)
            .filter(user_model.workspace_id.is_(None))
            .update({"workspace_id": workspace_id, "user_id": user_id}, synchronize_session=False)
        )


@router.get("/bootstrap-status", response_model=BootstrapStatusResponse)
def get_bootstrap_status(db: Annotated[Session, Depends(get_db)]) -> BootstrapStatusResponse:
    """Reports instance authentication and public signup policy flags.

    Args:
        db (Session): Database session.

    Returns:
        BootstrapStatusResponse: Bootstrap and signup policy flags; ``needs_setup`` is true for a
        self-hosted instance that has no account yet.
    """
    settings = get_settings()
    sso = sso_config()
    return BootstrapStatusResponse(
        needs_setup=instance_needs_setup(db),
        deployment_mode=settings.deployment_mode,
        auth_mode=settings.auth_mode,
        allow_public_signup=settings.allow_public_signup,
        sso_label=sso.button_label if sso.ready else None,
        social_providers=[
            name for name in ("google", "github", "microsoft") if _get_social_oauth_config(name)
        ],
    )


@router.get("/invitation-preview", response_model=InvitationPreviewResponse)
def get_invitation_preview(
    token: Annotated[str, Query(min_length=8)],
    db: Annotated[Session, Depends(get_db)],
) -> InvitationPreviewResponse:
    """Validates an invitation token and returns the target organization name, email, and role."""
    inv_hash = hash_token(token.strip())
    invitation = (
        db.query(WorkspaceInvitation).filter(WorkspaceInvitation.token_hash == inv_hash).first()
    )
    now = datetime.now(UTC)
    if (
        not invitation
        or invitation.accepted_at is not None
        or (
            invitation.expires_at.replace(tzinfo=UTC)
            if invitation.expires_at.tzinfo is None
            else invitation.expires_at
        )
        <= now
    ):
        raise DomainError("Invalid or expired workspace invitation.", status_code=400)

    ws = db.query(Workspace.name).filter(Workspace.id == invitation.workspace_id).first()
    return InvitationPreviewResponse(
        workspace_name=ws[0] if ws else "Organization",
        email=invitation.email,
        role=invitation.role,
    )


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> RegisterResponse:
    """Registers a new local user, provisions a personal workspace, and sends a verification email.

    Args:
        payload (RegisterRequest): Registration credentials and optional invitation token.
        request (Request): Incoming HTTP request.
        db (Session): Database session dependency.

    Returns:
        RegisterResponse: Confirmation that the account was created and verification email sent.
    """
    ip = _client_ip(request)
    settings = get_settings()
    if settings.auth_mode == "oidc":
        raise DomainError("Local registration is disabled in OIDC-only mode.", status_code=403)

    email = _normalize_email(payload.email)

    invitation: WorkspaceInvitation | None = None
    if payload.invitation_token:
        inv_hash = hash_token(payload.invitation_token.strip())
        invitation = (
            db.query(WorkspaceInvitation).filter(WorkspaceInvitation.token_hash == inv_hash).first()
        )
        now = datetime.now(UTC)
        if (
            not invitation
            or invitation.accepted_at is not None
            or invitation.email != email
            or (
                invitation.expires_at.replace(tzinfo=UTC)
                if invitation.expires_at.tzinfo is None
                else invitation.expires_at
            )
            <= now
        ):
            raise DomainError("Invalid or expired workspace invitation.", status_code=400)
        # [Legacy Tokens] Personal workspaces never accept collaborators, even via old invites
        ensure_collaborative_workspace(db, invitation.workspace_id, "Invitations")
    elif not settings.allow_public_signup:
        raise DomainError(
            "Public registration is disabled. Please request a workspace invitation.",
            error_code="SIGNUP_DISABLED",
            status_code=403,
        )

    if db.query(User.id).filter(User.email == email).first():
        raise DomainError("An account with this email already exists.", status_code=409)

    user = User(
        email=email,
        full_name=payload.full_name.strip() if payload.full_name else None,
        password_hash=hash_password(payload.password),
        # [Invitations] The invitation link reached this address, which proves it: no second
        # email is needed (and there may be no email server on a self-hosted instance)
        email_verified=invitation is not None,
        is_superadmin=False,
        auth_provider="local",
    )
    db.add(user)
    db.flush()

    audit_workspace_id: str
    if invitation is not None:
        # [Onboarding] Invited users join the target organization directly without an extra personal workspace
        db.add(
            WorkspaceMember(
                workspace_id=invitation.workspace_id,
                user_id=user.id,
                role=invitation.role,
            )
        )
        invitation.accepted_at = datetime.now(UTC)
        audit_workspace_id = invitation.workspace_id
    else:
        ws_name = (
            payload.workspace_name.strip()
            if payload.workspace_name and payload.workspace_name.strip()
            else "Personal Workspace"
        )
        requested_tier = (payload.plan_tier or "").strip().lower()
        if requested_tier in {"personal", "team", "enterprise", "self_hosted"}:
            resolved_tier = requested_tier
        elif payload.workspace_name and payload.workspace_name.strip():
            resolved_tier = "team"
        else:
            resolved_tier = "personal"

        personal_ws = Workspace(
            name=ws_name,
            slug=_slugify(ws_name),
            plan_tier=resolved_tier,
            owner_id=user.id,
        )
        db.add(personal_ws)
        db.flush()

        db.add(
            WorkspaceMember(
                workspace_id=personal_ws.id,
                user_id=user.id,
                role=WorkspaceRole.OWNER.value,
            )
        )
        audit_workspace_id = personal_ws.id

    if not user.email_verified:
        raw_verify_token = f"ver_{secrets.token_urlsafe(32)}"
        auth_cache.set_json(
            f"email_verify:{hash_token(raw_verify_token)}",
            {"user_id": user.id},
            ttl_seconds=86400,
        )
        send_verification_email(to_email=user.email, verification_token=raw_verify_token)

    record_audit_event(
        db=db,
        action="auth.register",
        workspace_id=audit_workspace_id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        metadata={"email_verified": user.email_verified},
        ip_address=ip,
    )
    db.commit()

    if user.email_verified:
        return RegisterResponse(
            verification_required=False,
            email=user.email,
            message="Account created. You can sign in now.",
        )
    return RegisterResponse(
        verification_required=True,
        email=user.email,
        message="Account created. Please check your email to verify your address before signing in.",
    )


@router.post("/login", response_model=AuthTokenResponse)
@limiter.limit("10/minute")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthTokenResponse:
    """Authenticates a user with email and password, issuing a JWT and rotating refresh cookie.

    Args:
        payload (LoginRequest): Email and password credentials.
        request (Request): Incoming HTTP request.
        response (Response): HTTP response for setting the HttpOnly refresh cookie.
        db (Session): Database session dependency.

    Returns:
        AuthTokenResponse: Access token, user profile, and workspace memberships.
    """
    ip = _client_ip(request)
    email = _normalize_email(payload.email)

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise DomainError(
            "Invalid email or password.", error_code="INVALID_CREDENTIALS", status_code=401
        )
    if not user.is_active:
        raise DomainError("User account is disabled.", error_code="USER_INACTIVE", status_code=403)
    if not user.email_verified:
        raise DomainError(
            "Please verify your email address before signing in.",
            error_code="EMAIL_NOT_VERIFIED",
            status_code=403,
        )

    workspaces = _list_user_workspaces(db, user.id)
    if not workspaces:
        raise DomainError("User has no workspace membership.", status_code=403)

    active_ws_id = workspaces[0].id
    user.last_login_at = datetime.now(UTC)
    raw_refresh, _ = issue_refresh_token(
        db=db,
        user_id=user.id,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    record_audit_event(
        db=db,
        action="auth.login",
        workspace_id=active_ws_id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=ip,
    )
    db.commit()

    settings = get_settings()
    access_token = create_access_token(user.id, user.token_version, workspace_id=active_ws_id)
    _set_refresh_cookie(response, raw_refresh)

    return AuthTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_superadmin=user.is_superadmin,
            auth_provider=user.auth_provider,
        ),
        active_workspace_id=active_ws_id,
        workspaces=workspaces,
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    payload: RefreshRequest | None = None,
    refresh_cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> AuthTokenResponse:
    """Rotates the refresh token and issues a fresh short-lived JWT access token.

    Args:
        request (Request): Incoming HTTP request.
        response (Response): HTTP response for setting the rotated HttpOnly cookie.
        db (Session): Database session dependency.
        payload (RefreshRequest | None, optional): Optional body token for non-browser clients.
        refresh_cookie (str | None, optional): HttpOnly refresh token cookie.

    Returns:
        AuthTokenResponse: Fresh access token and user workspace summary.
    """
    raw_token = (
        payload.refresh_token if payload and payload.refresh_token else None
    ) or refresh_cookie
    if not raw_token:
        raise DomainError("Refresh token missing.", error_code="MISSING_REFRESH", status_code=401)

    user, new_raw, _ = rotate_refresh_token(
        db=db,
        raw_token=raw_token,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    workspaces = _list_user_workspaces(db, user.id)
    if not workspaces:
        raise DomainError("User has no workspace membership.", status_code=403)

    active_ws_id = workspaces[0].id
    settings = get_settings()
    access_token = create_access_token(user.id, user.token_version, workspace_id=active_ws_id)
    _set_refresh_cookie(response, new_raw)

    return AuthTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_superadmin=user.is_superadmin,
            auth_provider=user.auth_provider,
        ),
        active_workspace_id=active_ws_id,
        workspaces=workspaces,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    refresh_cookie: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> None:
    """Revokes the active refresh token family and clears the HttpOnly cookie.

    Args:
        response (Response): HTTP response used to delete the cookie.
        db (Session): Database session dependency.
        refresh_cookie (str | None, optional): HttpOnly refresh token cookie.
    """
    if refresh_cookie:
        row = (
            db.query(RefreshToken)
            .filter(RefreshToken.token_hash == hash_token(refresh_cookie))
            .first()
        )
        if row:
            revoke_refresh_token_family(db, row.family_id)
            db.commit()
    response.delete_cookie(key=REFRESH_COOKIE_NAME, path="/")


@router.get("/me", response_model=AuthMeResponse)
def get_me(
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthMeResponse:
    """Returns the authenticated user's profile, active workspace role, and permissions."""
    user_row = db.query(User).filter(User.id == ctx.user_id).first()
    provider_name = user_row.auth_provider if user_row else "local"
    full_name = user_row.full_name if user_row else ctx.full_name
    has_password = bool(user_row and user_row.password_hash)
    return AuthMeResponse(
        user=UserSummary(
            id=ctx.user_id,
            email=ctx.email,
            full_name=full_name,
            is_superadmin=ctx.is_superadmin,
            is_instance_admin=ctx.auth_method == "jwt"
            and is_instance_admin(db, ctx.user_id, ctx.is_superadmin),
            auth_provider=provider_name,
            has_password=has_password,
        ),
        active_workspace_id=ctx.workspace_id,
        active_role=ctx.role,
        permissions=sorted(ctx.permissions),
        workspaces=_list_user_workspaces(db, ctx.user_id),
    )


@router.patch("/me", response_model=AuthMeResponse)
def update_my_profile(
    payload: UpdateProfileRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthMeResponse:
    """Updates the currently authenticated user's profile information."""
    user = db.query(User).filter(User.id == ctx.user_id).first()
    if not user or not user.is_active:
        raise DomainError("User account not found or inactive.", status_code=404)

    user.full_name = (
        payload.full_name.strip() if payload.full_name and payload.full_name.strip() else None
    )
    record_audit_event(
        db=db,
        action="auth.profile_update",
        workspace_id=ctx.workspace_id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return AuthMeResponse(
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_superadmin=user.is_superadmin,
            is_instance_admin=is_instance_admin(db, user.id, user.is_superadmin),
            auth_provider=user.auth_provider,
            has_password=bool(user.password_hash),
        ),
        active_workspace_id=ctx.workspace_id,
        active_role=ctx.role,
        permissions=sorted(ctx.permissions),
        workspaces=_list_user_workspaces(db, ctx.user_id),
    )


@router.post("/change-password", status_code=status.HTTP_200_OK)
def change_my_password(
    payload: ChangePasswordRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(get_auth_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    """Updates or sets the authenticated user's Argon2id password."""
    user = db.query(User).filter(User.id == ctx.user_id).first()
    if not user or not user.is_active:
        raise DomainError("User account not found or inactive.", status_code=404)

    if user.password_hash:
        if not payload.current_password or not verify_password(
            payload.current_password, user.password_hash
        ):
            raise DomainError(
                "Current password is incorrect.",
                error_code="INVALID_CREDENTIALS",
                status_code=400,
            )

    user.password_hash = hash_password(payload.new_password)
    record_audit_event(
        db=db,
        action="auth.password_change",
        workspace_id=ctx.workspace_id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/verify-email", response_model=AuthTokenResponse)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthTokenResponse:
    """Confirms a user's email address using a single-use token and issues an active session."""
    cache_key = f"email_verify:{hash_token(payload.token.strip())}"
    cached = auth_cache.get_json(cache_key)
    if not cached or not cached.get("user_id"):
        raise DomainError(
            "Invalid or expired email verification link.",
            error_code="INVALID_VERIFICATION_TOKEN",
            status_code=400,
        )

    user = db.query(User).filter(User.id == cached["user_id"]).first()
    if not user or not user.is_active:
        raise DomainError("User account not found or inactive.", status_code=404)

    workspaces = _list_user_workspaces(db, user.id)
    if not workspaces:
        raise DomainError("User has no workspace membership.", status_code=403)

    active_ws_id = workspaces[0].id
    user.email_verified = True
    user.last_login_at = datetime.now(UTC)
    ip = _client_ip(request)
    raw_refresh, _ = issue_refresh_token(
        db=db,
        user_id=user.id,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    record_audit_event(
        db=db,
        action="auth.email_verified",
        workspace_id=active_ws_id,
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=ip,
    )
    db.commit()
    auth_cache.delete(cache_key)

    settings = get_settings()
    access_token = create_access_token(user.id, user.token_version, workspace_id=active_ws_id)
    _set_refresh_cookie(response, raw_refresh)

    return AuthTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_superadmin=user.is_superadmin,
            auth_provider=user.auth_provider,
        ),
        active_workspace_id=active_ws_id,
        workspaces=workspaces,
    )


@router.post("/resend-verification", response_model=ForgotPasswordResponse)
@limiter.limit("3/minute")
def resend_verification_email(
    payload: ForgotPasswordRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> ForgotPasswordResponse:
    """Re-sends the email verification link for an unverified local account."""
    email = _normalize_email(payload.email)
    user = (
        db.query(User)
        .filter(User.email == email, User.is_active == True, User.email_verified == False)  # noqa: E712
        .first()
    )
    if user:
        raw_verify_token = f"ver_{secrets.token_urlsafe(32)}"
        auth_cache.set_json(
            f"email_verify:{hash_token(raw_verify_token)}",
            {"user_id": user.id},
            ttl_seconds=86400,
        )
        send_verification_email(to_email=user.email, verification_token=raw_verify_token)

    return ForgotPasswordResponse(
        message="If an unverified account matches that address, a verification email has been sent.",
    )


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
@limiter.limit("5/minute")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> ForgotPasswordResponse:
    """Issues a short-lived password reset token and emails the reset link via SMTP."""
    ip = _client_ip(request)
    email = _normalize_email(payload.email)
    user = db.query(User).filter(User.email == email, User.is_active == True).first()  # noqa: E712

    if user:
        raw_token = f"rst_{secrets.token_urlsafe(32)}"
        auth_cache.set_json(
            f"pw_reset:{hash_token(raw_token)}",
            {"user_id": user.id},
            ttl_seconds=1800,
        )
        send_password_reset_email(to_email=user.email, reset_token=raw_token)
        record_audit_event(
            db=db,
            action="auth.password_reset_request",
            actor_user_id=user.id,
            resource_type="user",
            resource_id=user.id,
            ip_address=ip,
            commit=True,
        )

    return ForgotPasswordResponse(
        message="If an account matches that address, a password reset email has been sent.",
    )


@router.post("/reset-password", status_code=status.HTTP_200_OK)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    """Completes a password reset, updates the Argon2id hash, and revokes active sessions."""
    cache_key = f"pw_reset:{hash_token(payload.token.strip())}"
    cached = auth_cache.get_json(cache_key)
    if not cached or not cached.get("user_id"):
        raise DomainError(
            "Invalid or expired password reset token.",
            error_code="INVALID_RESET_TOKEN",
            status_code=400,
        )

    user = db.query(User).filter(User.id == cached["user_id"]).first()
    if not user or not user.is_active:
        raise DomainError("User account not found or inactive.", status_code=404)

    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    (
        db.query(RefreshToken)
        .filter(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .update({"revoked_at": datetime.now(UTC)}, synchronize_session=False)
    )
    record_audit_event(
        db=db,
        action="auth.password_reset_complete",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_client_ip(request),
    )
    db.commit()
    auth_cache.delete(cache_key)
    return {"message": "Password updated successfully."}


def _get_social_oauth_config(provider: str) -> dict[str, str] | None:
    """Returns OAuth2 endpoints and credentials for Google, GitHub, or Microsoft if configured."""
    settings = get_settings()
    key = provider.strip().lower()
    if key == "google" and settings.google_client_id and settings.google_client_secret:
        return {
            "provider": "google",
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret.get_secret_value(),
            "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_url": "https://oauth2.googleapis.com/token",
            "userinfo_url": "https://openidconnect.googleapis.com/v1/userinfo",
            "scope": "openid email profile",
        }
    if key == "github" and settings.github_client_id and settings.github_client_secret:
        return {
            "provider": "github",
            "client_id": settings.github_client_id,
            "client_secret": settings.github_client_secret.get_secret_value(),
            "auth_url": "https://github.com/login/oauth/authorize",
            "token_url": "https://github.com/login/oauth/access_token",
            "userinfo_url": "https://api.github.com/user",
            "scope": "read:user user:email",
        }
    if key == "microsoft" and settings.microsoft_client_id and settings.microsoft_client_secret:
        tenant = settings.microsoft_tenant_id or "common"
        return {
            "provider": "microsoft",
            "client_id": settings.microsoft_client_id,
            "client_secret": settings.microsoft_client_secret.get_secret_value(),
            "auth_url": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize",
            "token_url": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
            "userinfo_url": "https://graph.microsoft.com/oidc/userinfo",
            "scope": "openid email profile",
        }
    return None


def _ensure_active(user: User) -> None:
    """Refuses single sign-on for a deactivated account.

    The identity provider may still know the person (or not yet have removed them); the
    platform's own deactivation wins.

    Args:
        user (User): Account the provider matched.

    Raises:
        DomainError: 403 when the account is deactivated.
    """
    if not user.is_active:
        raise DomainError(
            "This account is deactivated. Contact your administrator.",
            error_code="USER_INACTIVE",
            status_code=403,
        )


def _complete_oauth_login(
    db: Session,
    request: Request,
    email: str,
    full_name: str | None,
    provider: str,
    external_subject: str | None,
) -> RedirectResponse:
    """Provisions or links an OAuth/OIDC user, sets the HttpOnly refresh cookie, and redirects."""
    settings = get_settings()
    normalized = _normalize_email(email)
    user = db.query(User).filter(User.email == normalized).first()
    if not user:
        user = User(
            email=normalized,
            full_name=full_name,
            email_verified=True,
            is_superadmin=False,
            auth_provider=provider,
            external_subject=external_subject,
            last_login_at=datetime.now(UTC),
        )
        db.add(user)
        db.flush()
        ws = Workspace(
            name="Personal Workspace",
            slug=_slugify(normalized.split("@")[0]),
            plan_tier="personal",
            owner_id=user.id,
        )
        db.add(ws)
        db.flush()
        db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role=WorkspaceRole.OWNER.value))
    else:
        _ensure_active(user)
        if not user.email_verified:
            # [Security] Neutralize any unverified local password when a verified OAuth provider claims the email
            user.email_verified = True
            user.password_hash = None
            user.token_version += 1
        user.last_login_at = datetime.now(UTC)

    raw_refresh, _ = issue_refresh_token(
        db=db,
        user_id=user.id,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    record_audit_event(
        db=db,
        action=f"auth.oauth_{provider}",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_client_ip(request),
    )
    db.commit()

    redirect = RedirectResponse(url=settings.frontend_url, status_code=302)
    _set_refresh_cookie(redirect, raw_refresh)
    return redirect


@router.post("/oidc/discover", response_model=OidcDiscoverResponse)
def discover_oidc(payload: OidcDiscoverRequest) -> OidcDiscoverResponse:
    """Checks whether social OAuth2 (Google/GitHub/Microsoft) or enterprise OIDC is configured."""
    settings = get_settings()
    raw_provider = (payload.provider or "").strip().lower()

    if raw_provider in {"google", "github", "microsoft"}:
        cfg = _get_social_oauth_config(raw_provider)
        if cfg:
            return OidcDiscoverResponse(
                configured=True,
                provider_label=payload.provider or raw_provider,
                authorize_url=f"{settings.api_v1_prefix}/auth/oauth/{raw_provider}/login",
            )
        label = payload.provider or raw_provider
        if settings.deployment_mode == "self_hosted":
            prefix = raw_provider.upper()
            msg = (
                f"{label} sign-in is not configured. Add {prefix}_CLIENT_ID and "
                f"{prefix}_CLIENT_SECRET to .env (callback: "
                f"{settings.backend_url.rstrip('/')}{settings.api_v1_prefix}/auth/oauth/{raw_provider}/callback)."
            )
        else:
            msg = f"{label} sign-in is currently unavailable. Please sign in with your email."
        return OidcDiscoverResponse(
            configured=False,
            provider_label=label,
            authorize_url=None,
            message=msg,
        )

    provider_label = payload.provider or (
        payload.email.split("@")[1] if payload.email and "@" in payload.email else "Enterprise SSO"
    )
    sso = sso_config()
    if sso.ready:
        provider_label = payload.provider or sso.button_label
        query = urlencode({"provider": provider_label})
        return OidcDiscoverResponse(
            configured=True,
            provider_label=provider_label,
            authorize_url=f"{settings.api_v1_prefix}/auth/oidc/login?{query}",
        )
    sso_msg = (
        f"SSO/OIDC ({provider_label}) is not configured on this instance yet. "
        "An administrator can set it up in Settings > Instance."
        if settings.deployment_mode == "self_hosted"
        else f"No SSO connection is configured for {provider_label}. Contact your administrator or sign in with your email."
    )
    return OidcDiscoverResponse(
        configured=False,
        provider_label=provider_label,
        authorize_url=None,
        message=sso_msg,
    )


@router.get("/oauth/{provider}/login")
def social_oauth_login(provider: str) -> RedirectResponse:
    """Redirects the user to Google, GitHub, or Microsoft OAuth2 authorization screen."""
    cfg = _get_social_oauth_config(provider)
    if not cfg:
        raise DomainError(f"OAuth provider '{provider}' is not configured.", status_code=400)

    settings = get_settings()
    state = secrets.token_urlsafe(24)
    redirect_uri = (
        f"{settings.backend_url.rstrip('/')}{settings.api_v1_prefix}"
        f"/auth/oauth/{cfg['provider']}/callback"
    )
    auth_cache.set_json(
        f"oauth_state:{state}",
        {"provider": cfg["provider"], "redirect_uri": redirect_uri},
        ttl_seconds=600,
    )
    params = urlencode(
        {
            "client_id": cfg["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": cfg["scope"],
            "state": state,
        }
    )
    return RedirectResponse(url=f"{cfg['auth_url']}?{params}", status_code=302)


@router.get("/oauth/{provider}/callback")
async def social_oauth_callback(
    provider: str,
    code: Annotated[str, Query()],
    state: Annotated[str, Query()],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Exchanges the OAuth2 code for user identity, provisions session, and redirects to UI."""
    cfg = _get_social_oauth_config(provider)
    state_data = auth_cache.get_json(f"oauth_state:{state}")
    if not cfg or not state_data or state_data.get("provider") != cfg["provider"]:
        raise DomainError("Invalid or expired OAuth state.", status_code=400)
    auth_cache.delete(f"oauth_state:{state}")

    async with httpx.AsyncClient(timeout=10.0) as client:
        token_resp = await client.post(
            cfg["token_url"],
            data={
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "code": code,
                "redirect_uri": state_data["redirect_uri"],
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
        token_resp.raise_for_status()
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise DomainError("OAuth provider did not return an access_token.", status_code=502)

        user_resp = await client.get(
            cfg["userinfo_url"],
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
        user_resp.raise_for_status()
        profile = user_resp.json()

        email: str | None = None
        if cfg["provider"] == "google":
            if profile.get("email_verified") is not True:
                raise DomainError("Google account email address is not verified.", status_code=400)
            email = profile.get("email")
        elif cfg["provider"] == "github":
            # [Security] Always query /user/emails so we only accept a verified primary address
            emails_resp = await client.get(
                "https://api.github.com/user/emails",
                headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
            )
            if emails_resp.is_success:
                primary = next(
                    (e for e in emails_resp.json() if e.get("primary") and e.get("verified")),
                    None,
                )
                email = primary.get("email") if primary else None
        else:
            email = profile.get("email")

    if not email:
        raise DomainError(
            "OAuth provider did not supply a verified email address.", status_code=400
        )

    return _complete_oauth_login(
        db=db,
        request=request,
        email=str(email),
        full_name=str(profile.get("name")) if profile.get("name") else None,
        provider=cfg["provider"],
        external_subject=str(profile.get("sub") or profile.get("id") or "") or None,
    )


@router.get("/oidc/login")
async def oidc_login(
    provider: Annotated[str | None, Query()] = None,
) -> RedirectResponse:
    """Initiates an OIDC Authorization Code flow against the configured identity provider."""
    sso = sso_config()
    if not sso.ready:
        raise DomainError(
            "Single sign-on is not configured. An administrator can set it up in "
            "Settings > Instance.",
            status_code=400,
        )

    discovery_url = f"{sso.issuer_url.rstrip('/')}/.well-known/openid-configuration"
    async with httpx.AsyncClient(timeout=10.0) as client:
        disc_resp = await client.get(discovery_url)
        disc_resp.raise_for_status()
        metadata = disc_resp.json()

    auth_endpoint = metadata.get("authorization_endpoint")
    if not auth_endpoint:
        raise DomainError(
            "OIDC discovery document missing authorization_endpoint.", status_code=502
        )

    state = secrets.token_urlsafe(24)
    redirect_uri = oidc_redirect_uri()
    auth_cache.set_json(
        f"oidc_state:{state}",
        {"provider": provider or "oidc", "redirect_uri": redirect_uri},
        ttl_seconds=600,
    )
    params = urlencode(
        {
            "client_id": sso.client_id,
            "response_type": "code",
            "scope": "openid email profile",
            "redirect_uri": redirect_uri,
            "state": state,
        }
    )
    return RedirectResponse(url=f"{auth_endpoint}?{params}", status_code=302)


@router.get("/oidc/callback")
async def oidc_callback(
    code: Annotated[str, Query()],
    state: Annotated[str, Query()],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Handles the OIDC callback, provisions/links the user, and sets the HttpOnly refresh cookie."""
    sso = sso_config()
    state_data = auth_cache.get_json(f"oidc_state:{state}")
    if not state_data or not sso.ready:
        raise DomainError("Invalid or expired OIDC state.", status_code=400)
    auth_cache.delete(f"oidc_state:{state}")

    discovery_url = f"{sso.issuer_url.rstrip('/')}/.well-known/openid-configuration"
    async with httpx.AsyncClient(timeout=10.0) as client:
        metadata = (await client.get(discovery_url)).json()
        token_resp = await client.post(
            metadata["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": state_data["redirect_uri"],
                "client_id": sso.client_id,
                "client_secret": sso.client_secret,
            },
        )
        token_resp.raise_for_status()
        tokens = token_resp.json()
        userinfo = (
            await client.get(
                metadata["userinfo_endpoint"],
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
        ).json()

    email = _normalize_email(str(userinfo.get("email", "")))
    sub = str(userinfo.get("sub", ""))
    full_name = userinfo.get("name")
    domain = email.rsplit("@", 1)[-1] if "@" in email else ""
    if not email or (sso.allowed_domains and domain not in sso.allowed_domains):
        # [Access Control] Only people of the organization's domains may sign in
        raise DomainError(
            "This account is not allowed to sign in to this instance.", status_code=403
        )

    user = db.query(User).filter(User.email == email).first()
    organization = instance_organization(db)
    if not user and organization is not None:
        # [Self-Hosted] People signing in through the company provider join its organization
        user = User(
            email=email,
            full_name=str(full_name) if full_name else None,
            email_verified=True,
            is_superadmin=False,
            auth_provider="oidc",
            external_subject=sub or None,
            last_login_at=datetime.now(UTC),
        )
        db.add(user)
        db.flush()
        db.add(
            WorkspaceMember(
                workspace_id=organization.id, user_id=user.id, role=WorkspaceRole.MEMBER.value
            )
        )
    elif not user:
        user = User(
            email=email,
            full_name=str(full_name) if full_name else None,
            email_verified=True,
            is_superadmin=False,
            auth_provider="oidc",
            external_subject=sub or None,
            last_login_at=datetime.now(UTC),
        )
        db.add(user)
        db.flush()
        ws = Workspace(
            name="Personal Workspace",
            slug=_slugify(email.split("@")[0]),
            plan_tier="personal",
            owner_id=user.id,
        )
        db.add(ws)
        db.flush()
        db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role=WorkspaceRole.OWNER.value))
    else:
        _ensure_active(user)
        if not user.email_verified:
            user.email_verified = True
            user.password_hash = None
            user.token_version += 1
        user.last_login_at = datetime.now(UTC)

    raw_refresh, _ = issue_refresh_token(
        db=db,
        user_id=user.id,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    record_audit_event(
        db=db,
        action="auth.oidc_login",
        actor_user_id=user.id,
        resource_type="user",
        resource_id=user.id,
        ip_address=_client_ip(request),
    )
    db.commit()

    redirect = RedirectResponse(url="/", status_code=302)
    _set_refresh_cookie(redirect, raw_refresh)
    return redirect
