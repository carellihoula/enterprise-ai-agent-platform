"""First-run setup of a self-hosted instance: creates the first administrator and organization.

Available only while a self-hosted instance has no account at all; afterwards people join on
invitation. It requires the setup code printed by the installer and in the backend logs, so
whoever reaches the address first cannot take over a fresh instance. The first administrator is
signed in directly: there may be no mail server yet to verify an address.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.auth import (
    AuthTokenResponse,
    UserSummary,
    _client_ip,
    _list_user_workspaces,
    _normalize_email,
    _set_refresh_cookie,
    _slugify,
)
from app.core.audit import record_audit_event
from app.core.auth import create_access_token, hash_password, issue_refresh_token
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import WorkspaceRole
from app.core.rate_limit import limiter
from app.models.auth import User, Workspace, WorkspaceMember
from app.services.instance import instance_needs_setup, lock_setup, setup_code_matches

router = APIRouter(prefix="/auth", tags=["Authentication"])


class SetupRequest(BaseModel):
    """First administrator and organization of a self-hosted instance.

    Attributes:
        organization_name (str): Name of the organization (the first workspace).
        full_name (str): Administrator's name.
        email (str): Administrator's email, used to sign in.
        password (str): Administrator's password.
        setup_code (str): Code shown at the end of the installation and in the backend logs.
    """

    setup_code: str = Field(..., min_length=1, max_length=64)
    organization_name: str = Field(..., min_length=1, max_length=120)
    full_name: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)


@router.post("/setup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def setup_instance(
    payload: SetupRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AuthTokenResponse:
    """Creates the first administrator and organization, then signs the administrator in.

    Args:
        payload (SetupRequest): Organization and administrator details.
        request (Request): Incoming request.
        response (Response): Response receiving the refresh cookie.
        db (Session): Database session.

    Returns:
        AuthTokenResponse: Session of the new administrator.

    Raises:
        DomainError: 404 outside self-hosted mode, 409 once the instance is set up, 403 for a
            wrong setup code, 400 for an invalid email.
    """
    settings = get_settings()
    if settings.deployment_mode != "self_hosted":
        raise DomainError(
            "Instance setup is only available on self-hosted deployments.", status_code=404
        )
    if not setup_code_matches(payload.setup_code):
        raise DomainError(
            "This setup code is not right. It is shown at the end of the installation, and in "
            "the server logs: docker compose logs backend | grep 'Setup code'",
            error_code="INVALID_SETUP_CODE",
            status_code=403,
        )
    lock_setup(db)
    # [Single Use] Checked under the lock: two browsers cannot both become the first admin
    if not instance_needs_setup(db):
        raise DomainError(
            "This instance is already set up. Sign in instead.",
            error_code="ALREADY_SET_UP",
            status_code=409,
        )
    email = _normalize_email(payload.email)
    if "@" not in email:
        raise DomainError("Enter a valid email address.", status_code=400)

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        email_verified=True,
        is_superadmin=True,
        auth_provider="local",
        last_login_at=datetime.now(UTC),
    )
    db.add(user)
    db.flush()
    name = payload.organization_name.strip()
    workspace = Workspace(name=name, slug=_slugify(name), plan_tier="self_hosted", owner_id=user.id)
    db.add(workspace)
    db.flush()
    db.add(
        WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=WorkspaceRole.OWNER.value)
    )

    ip = _client_ip(request)
    raw_refresh, _ = issue_refresh_token(
        db=db, user_id=user.id, ip_address=ip, user_agent=request.headers.get("user-agent")
    )
    record_audit_event(
        db=db,
        action="instance.setup",
        workspace_id=workspace.id,
        actor_user_id=user.id,
        resource_type="workspace",
        resource_id=workspace.id,
        metadata={"organization": name},
        ip_address=ip,
    )
    db.commit()

    _set_refresh_cookie(response, raw_refresh)
    return AuthTokenResponse(
        access_token=create_access_token(user.id, user.token_version, workspace_id=workspace.id),
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserSummary(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_superadmin=user.is_superadmin,
            auth_provider=user.auth_provider,
            has_password=True,
        ),
        active_workspace_id=workspace.id,
        workspaces=_list_user_workspaces(db, user.id),
    )
