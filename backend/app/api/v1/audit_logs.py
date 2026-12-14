"""Workspace audit log: browse with filters and pages, and export for compliance.

Reserved to roles with the ``audit:read`` permission (owners and admins by default).
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.services.audit_log import (
    EXPORT_MAX_ROWS,
    AuditFilters,
    actors_for,
    after_cursor,
    encode_cursor,
    export_csv,
    export_json,
    filtered_query,
    workspace_actors,
)

router = APIRouter(prefix="/workspaces", tags=["Audit Log"])

AuditReader = Annotated[AuthContext, Depends(require_permission(Permission.AUDIT_READ.value))]


class AuditLogResponse(BaseModel):
    """Public audit log entry, with who did it."""

    id: str
    action: str
    actor_user_id: str | None = None
    actor_name: str | None = None
    actor_email: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    metadata_json: dict[str, Any]
    ip_address: str | None = None
    created_at: datetime


class AuditLogPage(BaseModel):
    """One page of events, newest first."""

    items: list[AuditLogResponse]
    next_cursor: str | None = None


class AuditActor(BaseModel):
    """Someone who appears in the log, for the person filter."""

    id: str
    name: str | None
    email: str


def _scoped(ctx: AuthContext, workspace_id: str) -> None:
    """Refuses to read another workspace's log than the active one.

    Args:
        ctx (AuthContext): Caller.
        workspace_id (str): Workspace in the path.

    Raises:
        DomainError: 403 when they differ.
    """
    if ctx.workspace_id != workspace_id:
        raise DomainError(
            "Switch active workspace via X-Workspace-Id header before managing this workspace.",
            error_code="WORKSPACE_MISMATCH",
            status_code=403,
        )


def _filters(
    action: str | None, actor_user_id: str | None, since: datetime | None, until: datetime | None
) -> AuditFilters:
    """Builds the filters shared by the list and the export.

    Args:
        action (str | None): Action or action family.
        actor_user_id (str | None): Person.
        since (datetime | None): Start, inclusive.
        until (datetime | None): End, exclusive.

    Returns:
        AuditFilters: The filters.

    Raises:
        DomainError: 422 when the period ends before it starts.
    """
    if since and until and until <= since:
        raise DomainError("The end of the period must be after its start.", status_code=422)
    return AuditFilters(
        action=(action or "").strip() or None,
        actor_user_id=actor_user_id or None,
        since=since,
        until=until,
    )


@router.get("/{workspace_id}/audit-logs", response_model=AuditLogPage)
def list_audit_logs(
    workspace_id: str,
    ctx: AuditReader,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
    action: Annotated[str | None, Query(max_length=100)] = None,
    actor_user_id: Annotated[str | None, Query(max_length=36)] = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> AuditLogPage:
    """Lists the workspace's events, newest first, one page at a time.

    Args:
        workspace_id (str): Workspace.
        ctx (AuthContext): Caller with ``audit:read``.
        db (Session): Database session.
        limit (int, optional): Page size. Defaults to 50.
        cursor (str | None, optional): ``next_cursor`` of the previous page.
        action (str | None, optional): Exact action, or a family such as ``agent``.
        actor_user_id (str | None, optional): Only this person's actions.
        since (datetime | None, optional): Events at or after this time.
        until (datetime | None, optional): Events before this time.

    Returns:
        AuditLogPage: Events and the cursor of the next page, if any.

    Raises:
        DomainError: 403 for another workspace, 422 for a bad cursor or period.
    """
    _scoped(ctx, workspace_id)
    query = filtered_query(db, workspace_id, _filters(action, actor_user_id, since, until))
    if cursor:
        query = after_cursor(query, cursor)
    rows = query.limit(limit + 1).all()
    page = rows[:limit]
    actors = actors_for(db, {row.actor_user_id for row in page if row.actor_user_id})
    items = []
    for row in page:
        actor = actors.get(row.actor_user_id or "")
        items.append(
            AuditLogResponse(
                id=row.id,
                action=row.action,
                actor_user_id=row.actor_user_id,
                actor_name=actor.name if actor else None,
                actor_email=actor.email if actor else None,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                metadata_json=row.metadata_json or {},
                ip_address=row.ip_address,
                created_at=row.created_at,
            )
        )
    return AuditLogPage(
        items=items, next_cursor=encode_cursor(page[-1]) if len(rows) > limit else None
    )


@router.get("/{workspace_id}/audit-logs/actors", response_model=list[AuditActor])
def list_audit_actors(
    workspace_id: str, ctx: AuditReader, db: Annotated[Session, Depends(get_db)]
) -> list[AuditActor]:
    """Lists the people who appear in the workspace's log, including former members.

    Args:
        workspace_id (str): Workspace.
        ctx (AuthContext): Caller with ``audit:read``.
        db (Session): Database session.

    Returns:
        list[AuditActor]: People, sorted by name.
    """
    _scoped(ctx, workspace_id)
    return [
        AuditActor(id=uid, name=actor.name, email=actor.email)
        for uid, actor in workspace_actors(db, workspace_id)
    ]


@router.get("/{workspace_id}/audit-logs/export")
def export_audit_logs(
    workspace_id: str,
    request: Request,
    ctx: AuditReader,
    db: Annotated[Session, Depends(get_db)],
    format: Literal["csv", "json"] = "csv",
    action: Annotated[str | None, Query(max_length=100)] = None,
    actor_user_id: Annotated[str | None, Query(max_length=36)] = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> Response:
    """Downloads the filtered events as CSV or JSON, newest first.

    Args:
        workspace_id (str): Workspace.
        request (Request): Incoming request, for the audit log.
        ctx (AuthContext): Caller with ``audit:read``.
        db (Session): Database session.
        format (Literal["csv", "json"], optional): File format. Defaults to CSV.
        action (str | None, optional): Exact action, or a family such as ``agent``.
        actor_user_id (str | None, optional): Only this person's actions.
        since (datetime | None, optional): Events at or after this time.
        until (datetime | None, optional): Events before this time.

    Returns:
        Response: The file, at most 50,000 events.

    Raises:
        DomainError: 403 for another workspace, 422 for a bad period.
    """
    _scoped(ctx, workspace_id)
    filters = _filters(action, actor_user_id, since, until)
    query = filtered_query(db, workspace_id, filters)
    # [Snapshot] Built before the export is recorded, so the file never lists its own export
    body = "".join(export_csv(db, query) if format == "csv" else export_json(db, query))
    # [Accountability] Exports take data out of the platform: who did it must be traceable
    record_audit_event(
        db=db,
        action="audit.export",
        workspace_id=workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="workspace",
        resource_id=workspace_id,
        metadata={
            "format": format,
            "action": filters.action,
            "actor_user_id": filters.actor_user_id,
            "since": filters.since.isoformat() if filters.since else None,
            "until": filters.until.isoformat() if filters.until else None,
            "max_rows": EXPORT_MAX_ROWS,
        },
        ip_address=request.client.host if request.client else None,
        commit=True,
    )
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    media = "text/csv; charset=utf-8" if format == "csv" else "application/json"
    return Response(
        content=body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="audit-log-{stamp}.{format}"'},
    )
