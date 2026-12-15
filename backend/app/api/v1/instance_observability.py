"""Instance administration: copy of the traces sent to the company's own observability tool.

Self-hosted only. On the SaaS every company shares the instance, so a single export target
would receive every company's traces: these routes answer 404 there and only the built-in
observability (Logs & Traces, Usage) exists.
"""

from typing import Annotated, Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.instance_admin import AdminContext, CheckResult
from app.core.audit import record_audit_event
from app.core.auth import AuthContext
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import DomainError
from app.services.instance_settings import EXPORT_SECTION, export_config, masked, save_section
from app.services.observability.export import export_processor, send_test_trace

router = APIRouter(prefix="/admin/instance", tags=["Instance Administration"])

_SECRET_FIELDS = ("secret_key", "api_key", "headers")


def require_self_hosted(ctx: AdminContext) -> AuthContext:
    """Allows the export settings only on self-hosted installs.

    Args:
        ctx (AuthContext): Instance administrator.

    Returns:
        AuthContext: The caller, when allowed.

    Raises:
        DomainError: 404 on the SaaS, where traces never leave the platform.
    """
    if get_settings().deployment_mode != "self_hosted":
        raise DomainError(
            "Trace export is only available on self-hosted installs.",
            error_code="EXPORT_UNAVAILABLE",
            status_code=404,
        )
    return ctx


ExportAdmin = Annotated[AuthContext, Depends(require_self_hosted)]


class ExportSettings(BaseModel):
    """Trace export settings, secrets masked."""

    enabled: bool = False
    tool: Literal["langfuse", "phoenix", "otlp"] = "otlp"
    endpoint: str = Field(default="", max_length=500)
    public_key: str = Field(default="", max_length=200)
    secret_key: str = Field(default="", max_length=500)
    api_key: str = Field(default="", max_length=500)
    headers: str = Field(default="", max_length=2000)
    include_content: bool = False


class ExportSettingsResponse(ExportSettings):
    """Saved settings and where they come from."""

    source: str


@router.get("/observability-export", response_model=ExportSettingsResponse)
def get_export(ctx: ExportAdmin) -> ExportSettingsResponse:
    """Returns the trace export settings, secrets masked.

    Args:
        ctx (AuthContext): Instance administrator of a self-hosted install.

    Returns:
        ExportSettingsResponse: Settings and where they come from.
    """
    config = export_config()
    return ExportSettingsResponse(
        enabled=config.enabled,
        tool=config.tool,
        endpoint=config.endpoint,
        public_key=config.public_key,
        secret_key=masked(config.secret_key),
        api_key=masked(config.api_key),
        headers=masked(config.raw_headers),
        include_content=config.include_content,
        source=config.source,
    )


def _validate(payload: ExportSettings) -> None:
    """Rejects settings that cannot export.

    Args:
        payload (ExportSettings): Settings to save.

    Raises:
        DomainError: 422 for a missing or non-HTTP address, or missing Langfuse keys.
    """
    if not payload.enabled:
        return
    url = urlparse(payload.endpoint.strip())
    if url.scheme not in ("http", "https") or not url.netloc:
        raise DomainError(
            "Enter the tool's address, starting with http:// or https://.", status_code=422
        )
    if payload.tool == "langfuse" and not (payload.public_key.strip() and payload.secret_key):
        raise DomainError("Langfuse needs a public key and a secret key.", status_code=422)


@router.put("/observability-export", response_model=ExportSettingsResponse)
def update_export(
    payload: ExportSettings, ctx: ExportAdmin, db: Annotated[Session, Depends(get_db)]
) -> ExportSettingsResponse:
    """Saves the trace export settings and applies them without a restart.

    Args:
        payload (ExportSettings): New settings; a masked secret keeps the stored one.
        ctx (AuthContext): Instance administrator of a self-hosted install.
        db (Session): Database session, for the audit log.

    Returns:
        ExportSettingsResponse: Saved settings.

    Raises:
        DomainError: 422 when the settings cannot export.
    """
    _validate(payload)
    values = payload.model_dump()
    values["endpoint"] = payload.endpoint.strip()
    values["public_key"] = payload.public_key.strip()
    save_section(EXPORT_SECTION, values, _SECRET_FIELDS, ctx.user_id)
    # [Live Reload] This process switches now; the others within their refresh delay
    export_processor.refresh()
    record_audit_event(
        db=db,
        action="instance.observability_export_update",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="instance",
        metadata={
            "enabled": payload.enabled,
            "tool": payload.tool,
            "host": urlparse(values["endpoint"]).netloc,
            "include_content": payload.include_content,
        },
        commit=True,
    )
    return get_export(ctx)


@router.post("/observability-export/test", response_model=CheckResult)
def test_export(ctx: ExportAdmin) -> CheckResult:
    """Sends a test trace to the saved target.

    Args:
        ctx (AuthContext): Instance administrator of a self-hosted install.

    Returns:
        CheckResult: Whether the tool accepted the trace, or why not.
    """
    config = export_config()
    if not config.ready:
        return CheckResult(ok=False, message="Enable and save the export first.")
    ok, message = send_test_trace(config)
    return CheckResult(ok=ok, message=message)
