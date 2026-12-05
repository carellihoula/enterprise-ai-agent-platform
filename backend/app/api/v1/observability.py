"""API endpoints for the in-app observability dashboard (usage, cost, latency, traces).

All endpoints are scoped to the authenticated workspace resolved by ``get_auth_context``;
no endpoint accepts a workspace identifier from the client, which is what guarantees
tenants only ever see their own data.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.auth import AuthContext, require_permission
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.services.observability import queries
from app.services.observability.queries import Bucket, Dimension, TimeRange, UsageScope

router = APIRouter(prefix="/observability", tags=["Observability"])

_MAX_RANGE = timedelta(days=90)
_DEFAULT_RANGE = timedelta(days=7)
# [Cardinality] Hourly buckets beyond a week would return thousands of points
_MAX_HOURLY_RANGE = timedelta(days=7)

ObservabilityReader = Annotated[
    AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ.value))
]
DbSession = Annotated[Session, Depends(get_db)]


def resolve_usage_scope(
    ctx: ObservabilityReader,
    db: DbSession,
    user_id: str | None = None,
    group_id: str | None = None,
) -> UsageScope:
    """Validates the optional user or group filter shared by all dashboard endpoints.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.
        user_id (str | None, optional): Restrict results to this user.
        group_id (str | None, optional): Restrict results to this group's members.

    Returns:
        UsageScope: Validated scope; the workspace-wide scope when no filter is given.

    Raises:
        DomainError: If both filters are given, or the group is not in this workspace.
    """
    if user_id and group_id:
        raise DomainError(
            "Filter by either 'user_id' or 'group_id', not both.", error_code="INVALID_SCOPE"
        )
    if group_id and not queries.group_exists(db, ctx.workspace_id, group_id):
        # [Isolation] Same 404 for foreign and missing groups so ids cannot be probed
        raise DomainError("Group not found.", error_code="NOT_FOUND", status_code=404)
    return UsageScope(user_id=user_id or None, group_id=group_id or None)


ScopeFilter = Annotated[UsageScope, Depends(resolve_usage_scope)]


class SummaryResponse(BaseModel):
    """Headline usage, cost, reliability, and latency metrics for a time window."""

    start: datetime
    end: datetime
    calls: int
    errors: int
    error_rate: float
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    cost_usd: float
    unpriced_calls: int = Field(description="Calls on models without a catalog price")
    estimated_calls: int = Field(description="Calls whose token counts were estimated")
    latency_p50_ms: int | None
    latency_p95_ms: int | None
    ttft_p50_ms: int | None
    ttft_p95_ms: int | None


class TimeseriesPoint(BaseModel):
    """Aggregated usage for one time bucket."""

    bucket_start: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    errors: int


class BreakdownRow(BaseModel):
    """Aggregated usage for one group of a breakdown dimension."""

    key: str
    label: str
    sublabel: str | None
    calls: int
    tokens: int
    cost_usd: float
    avg_latency_ms: int
    errors: int


class LlmCallItem(BaseModel):
    """Single LLM call row for the calls table."""

    id: str
    started_at: str
    kind: str
    provider_id: str
    provider_name: str
    model: str
    agent_id: str | None
    agent_name: str | None
    user_id: str | None
    user_name: str | None
    session_id: str | None
    trace_id: str | None
    status: str
    error_type: str | None
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    reasoning_tokens: int
    usage_estimated: bool
    cost_usd: float | None
    latency_ms: int
    ttft_ms: int | None


class LlmCallPage(BaseModel):
    """Paginated list of LLM calls."""

    total: int
    items: list[LlmCallItem]


class TraceSpanItem(BaseModel):
    """Single span of a trace waterfall."""

    span_id: str
    parent_span_id: str | None
    kind: str
    name: str
    status: str
    started_at: str
    duration_ms: int
    attributes: dict[str, Any]


def _resolve_window(start: datetime | None, end: datetime | None) -> TimeRange:
    """Validates and normalizes the requested time window.

    Args:
        start (datetime | None): Requested inclusive start; defaults to 7 days before end.
        end (datetime | None): Requested exclusive end; defaults to now.

    Returns:
        TimeRange: Timezone-aware window.

    Raises:
        DomainError: If the window is inverted or exceeds 90 days.
    """
    resolved_end = end or datetime.now(UTC)
    resolved_start = start or (resolved_end - _DEFAULT_RANGE)
    # [Normalization] Naive datetimes from query strings are interpreted as UTC
    if resolved_end.tzinfo is None:
        resolved_end = resolved_end.replace(tzinfo=UTC)
    if resolved_start.tzinfo is None:
        resolved_start = resolved_start.replace(tzinfo=UTC)
    if resolved_start >= resolved_end:
        raise DomainError("'start' must be before 'end'.", error_code="INVALID_RANGE")
    if resolved_end - resolved_start > _MAX_RANGE:
        raise DomainError("Time range cannot exceed 90 days.", error_code="INVALID_RANGE")
    return TimeRange(start=resolved_start, end=resolved_end)


@router.get("/summary", response_model=SummaryResponse, status_code=status.HTTP_200_OK)
def get_summary(
    ctx: ObservabilityReader,
    db: DbSession,
    scope: ScopeFilter,
    start: datetime | None = None,
    end: datetime | None = None,
) -> SummaryResponse:
    """Returns headline metrics for the active workspace.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.
        scope (UsageScope): Validated user or group filter (``user_id``/``group_id``).
        start (datetime | None, optional): Window start. Defaults to 7 days ago.
        end (datetime | None, optional): Window end. Defaults to now.

    Returns:
        SummaryResponse: Aggregated metrics.
    """
    window = _resolve_window(start, end)
    data = queries.get_summary(db, ctx.workspace_id, window, scope)
    return SummaryResponse(start=window.start, end=window.end, **data)


@router.get("/timeseries", response_model=list[TimeseriesPoint], status_code=status.HTTP_200_OK)
def get_timeseries(
    ctx: ObservabilityReader,
    db: DbSession,
    scope: ScopeFilter,
    start: datetime | None = None,
    end: datetime | None = None,
    bucket: Bucket = "day",
) -> list[TimeseriesPoint]:
    """Returns usage aggregated per hour or day for the active workspace.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.
        scope (UsageScope): Validated user or group filter (``user_id``/``group_id``).
        start (datetime | None, optional): Window start. Defaults to 7 days ago.
        end (datetime | None, optional): Window end. Defaults to now.
        bucket (Bucket, optional): ``hour`` or ``day``. Defaults to ``day``.

    Returns:
        list[TimeseriesPoint]: Chronological buckets.

    Raises:
        DomainError: If hourly buckets are requested over more than 7 days.
    """
    window = _resolve_window(start, end)
    if bucket == "hour" and window.end - window.start > _MAX_HOURLY_RANGE:
        raise DomainError("Hourly buckets are limited to 7-day ranges.", error_code="INVALID_RANGE")
    rows = queries.get_timeseries(db, ctx.workspace_id, window, bucket, scope)
    return [TimeseriesPoint(**r) for r in rows]


@router.get("/breakdown", response_model=list[BreakdownRow], status_code=status.HTTP_200_OK)
def get_breakdown(
    ctx: ObservabilityReader,
    db: DbSession,
    scope: ScopeFilter,
    dimension: Dimension = "model",
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[BreakdownRow]:
    """Returns usage grouped by model, agent, call kind, tool, or user.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.
        scope (UsageScope): Validated user or group filter (``user_id``/``group_id``).
        dimension (Dimension, optional): Grouping dimension. Defaults to ``model``.
        start (datetime | None, optional): Window start. Defaults to 7 days ago.
        end (datetime | None, optional): Window end. Defaults to now.

    Returns:
        list[BreakdownRow]: Grouped rows.
    """
    window = _resolve_window(start, end)
    rows = queries.get_breakdown(db, ctx.workspace_id, window, dimension, scope)
    return [BreakdownRow(**r) for r in rows]


@router.get("/calls", response_model=LlmCallPage, status_code=status.HTTP_200_OK)
def list_calls(
    ctx: ObservabilityReader,
    db: DbSession,
    scope: ScopeFilter,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    call_status: Annotated[str | None, Query(alias="status")] = None,
    agent_id: str | None = None,
) -> LlmCallPage:
    """Lists individual LLM calls of the active workspace, newest first.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.
        scope (UsageScope): Validated user or group filter (``user_id``/``group_id``).
        start (datetime | None, optional): Window start. Defaults to 7 days ago.
        end (datetime | None, optional): Window end. Defaults to now.
        limit (int, optional): Page size (1-200). Defaults to 50.
        offset (int, optional): Page offset. Defaults to 0.
        call_status (str | None, optional): Status filter (``ok``, ``error``, ``cancelled``).
        agent_id (str | None, optional): Agent filter.

    Returns:
        LlmCallPage: Total count and requested page.
    """
    window = _resolve_window(start, end)
    total, items = queries.list_calls(
        db,
        ctx.workspace_id,
        window,
        limit=limit,
        offset=offset,
        status=call_status,
        agent_id=agent_id,
        scope=scope,
    )
    return LlmCallPage(total=total, items=[LlmCallItem(**i) for i in items])


@router.get(
    "/traces/{trace_id}", response_model=list[TraceSpanItem], status_code=status.HTTP_200_OK
)
def get_trace(ctx: ObservabilityReader, db: DbSession, trace_id: str) -> list[TraceSpanItem]:
    """Returns the span waterfall of one trace belonging to the active workspace.

    Args:
        ctx (AuthContext): Authenticated context with ``observability:read``.
        db (Session): Database session.
        trace_id (str): Hex trace identifier.

    Returns:
        list[TraceSpanItem]: Spans ordered by start time.

    Raises:
        DomainError: If the trace does not exist in this workspace.
    """
    spans = queries.get_trace(db, ctx.workspace_id, trace_id)
    if not spans:
        # [Isolation] Same 404 for foreign and missing traces so ids cannot be probed
        raise DomainError("Trace not found.", error_code="NOT_FOUND", status_code=404)
    return [TraceSpanItem(**s) for s in spans]
