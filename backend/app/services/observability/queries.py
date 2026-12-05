"""Workspace-scoped aggregation queries backing the in-app observability dashboard.

Every function takes ``workspace_id`` as a mandatory argument and applies it as the first
filter; callers must pass the authenticated workspace, never a client-supplied value. An
optional ``UsageScope`` narrows results to one user or one group of that workspace.
Percentiles use ``percentile_cont`` on PostgreSQL and fall back to in-Python computation
on other dialects (SQLite in tests).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, and_, case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models.auth import User, WorkspaceGroup, WorkspaceGroupMember
from app.models.entities import Agent, WorkspaceProviderConfig
from app.models.observability import LlmCall, TraceSpan

Bucket = Literal["hour", "day"]
Dimension = Literal["model", "agent", "kind", "tool", "user"]


@dataclass(frozen=True)
class TimeRange:
    """Half-open ``[start, end)`` time window for dashboard queries.

    Args:
        start (datetime): Inclusive lower bound (timezone-aware).
        end (datetime): Exclusive upper bound (timezone-aware).
    """

    start: datetime
    end: datetime


@dataclass(frozen=True)
class UsageScope:
    """Optional narrowing of dashboard queries to one user or one group.

    Group usage is computed from the group's current members, so a member's whole
    history follows them when they join or leave a group.

    Args:
        user_id (str | None, optional): Restrict to calls triggered by this user.
        group_id (str | None, optional): Restrict to calls of this group's members.
    """

    user_id: str | None = None
    group_id: str | None = None

    @property
    def is_filtered(self) -> bool:
        """Tells whether the scope narrows the workspace-wide view.

        Returns:
            bool: True when a user or group filter is set.
        """
        return self.user_id is not None or self.group_id is not None


WORKSPACE_SCOPE = UsageScope()


def _calls_scope(
    workspace_id: str, window: TimeRange, scope: UsageScope = WORKSPACE_SCOPE
) -> ColumnElement[bool]:
    """Builds the mandatory tenant and time filter for ``llm_calls``, plus the scope.

    Args:
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        scope (UsageScope, optional): User or group narrowing. Defaults to the workspace.

    Returns:
        ColumnElement[bool]: SQL filter expression.
    """
    clauses: list[ColumnElement[bool]] = [
        LlmCall.workspace_id == workspace_id,
        LlmCall.started_at >= window.start,
        LlmCall.started_at < window.end,
    ]
    if scope.user_id is not None:
        clauses.append(LlmCall.user_id == scope.user_id)
    if scope.group_id is not None:
        # [Isolation] The group must belong to the same workspace, so a foreign group id
        # resolves to no members instead of exposing another tenant's membership
        members = (
            select(WorkspaceGroupMember.user_id)
            .join(WorkspaceGroup, WorkspaceGroup.id == WorkspaceGroupMember.group_id)
            .where(
                WorkspaceGroup.id == scope.group_id,
                WorkspaceGroup.workspace_id == workspace_id,
            )
        )
        clauses.append(LlmCall.user_id.in_(members))
    return and_(*clauses)


def group_exists(db: Session, workspace_id: str, group_id: str) -> bool:
    """Tells whether a group belongs to the workspace.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        group_id (str): Group UUID supplied by the client.

    Returns:
        bool: True when the group exists in this workspace.
    """
    found = db.scalar(
        select(WorkspaceGroup.id).where(
            WorkspaceGroup.id == group_id, WorkspaceGroup.workspace_id == workspace_id
        )
    )
    return found is not None


def _is_postgres(db: Session) -> bool:
    """Tells whether the session is bound to PostgreSQL.

    Args:
        db (Session): Active database session.

    Returns:
        bool: True for PostgreSQL connections.
    """
    return db.get_bind().dialect.name == "postgresql"


def _percentile(values: list[int], fraction: float) -> int | None:
    """Computes a linear-interpolated percentile, matching ``percentile_cont``.

    Args:
        values (list[int]): Unordered sample values.
        fraction (float): Percentile in ``[0, 1]``.

    Returns:
        int | None: Percentile value, or None for an empty sample.
    """
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower))


def _latency_percentiles(
    db: Session, column: Any, scope: ColumnElement[bool]
) -> tuple[int | None, int | None]:
    """Computes p50 and p95 of a latency column within a scope.

    Args:
        db (Session): Active database session.
        column (Any): ``LlmCall`` integer column to aggregate.
        scope (ColumnElement[bool]): Tenant and time filter.

    Returns:
        tuple[int | None, int | None]: ``(p50, p95)`` in milliseconds.
    """
    filters = and_(scope, column.is_not(None), LlmCall.status == "ok")
    if _is_postgres(db):
        row = db.execute(
            select(
                func.percentile_cont(0.5).within_group(column),
                func.percentile_cont(0.95).within_group(column),
            ).where(filters)
        ).one()
        return (
            round(row[0]) if row[0] is not None else None,
            round(row[1]) if row[1] is not None else None,
        )
    raw_values: list[Any] = list(db.scalars(select(column).where(filters)).all())
    values = [int(v) for v in raw_values]
    return _percentile(values, 0.5), _percentile(values, 0.95)


def _money(value: Decimal | float | None) -> float:
    """Converts an aggregated cost into a JSON-friendly float rounded to micro-dollars.

    Args:
        value (Decimal | float | None): Aggregated cost.

    Returns:
        float: Cost in USD.
    """
    return round(float(value or 0), 6)


def get_summary(
    db: Session, workspace_id: str, window: TimeRange, scope: UsageScope = WORKSPACE_SCOPE
) -> dict[str, Any]:
    """Aggregates headline usage, cost, reliability, and latency figures.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        scope (UsageScope, optional): User or group narrowing. Defaults to the workspace.

    Returns:
        dict[str, Any]: Summary metrics keyed by name.
    """
    filters = _calls_scope(workspace_id, window, scope)
    row = db.execute(
        select(
            func.count(LlmCall.id),
            func.coalesce(func.sum(case((LlmCall.status == "error", 1), else_=0)), 0),
            func.coalesce(func.sum(LlmCall.input_tokens), 0),
            func.coalesce(func.sum(LlmCall.output_tokens), 0),
            func.coalesce(func.sum(LlmCall.cached_input_tokens), 0),
            func.coalesce(func.sum(LlmCall.cost_usd), 0),
            func.coalesce(func.sum(case((LlmCall.cost_usd.is_(None), 1), else_=0)), 0),
            func.coalesce(func.sum(case((LlmCall.usage_estimated.is_(True), 1), else_=0)), 0),
        ).where(filters)
    ).one()
    calls, errors = int(row[0]), int(row[1])
    latency_p50, latency_p95 = _latency_percentiles(db, LlmCall.latency_ms, filters)
    ttft_p50, ttft_p95 = _latency_percentiles(db, LlmCall.ttft_ms, filters)
    return {
        "calls": calls,
        "errors": errors,
        "error_rate": round(errors / calls, 4) if calls else 0.0,
        "input_tokens": int(row[2]),
        "output_tokens": int(row[3]),
        "cached_input_tokens": int(row[4]),
        "cost_usd": _money(row[5]),
        "unpriced_calls": int(row[6]),
        "estimated_calls": int(row[7]),
        "latency_p50_ms": latency_p50,
        "latency_p95_ms": latency_p95,
        "ttft_p50_ms": ttft_p50,
        "ttft_p95_ms": ttft_p95,
    }


def _bucket_expression(db: Session, bucket: Bucket) -> Any:
    """Builds a dialect-specific expression truncating ``started_at`` to a UTC bucket.

    Args:
        db (Session): Active database session.
        bucket (Bucket): ``hour`` or ``day``.

    Returns:
        Any: SQL expression producing the bucket start as a naive UTC value.
    """
    if _is_postgres(db):
        # [Timezone] date_trunc on timestamptz follows the session TimeZone; convert to UTC
        # first so bucket boundaries never depend on the database server locale
        return func.date_trunc(bucket, func.timezone("UTC", LlmCall.started_at))
    pattern = "%Y-%m-%d %H:00:00" if bucket == "hour" else "%Y-%m-%d 00:00:00"
    return func.strftime(pattern, LlmCall.started_at)


def _truncate_utc(moment: datetime, bucket: Bucket) -> datetime:
    """Truncates a datetime to the start of its UTC bucket as a naive value.

    Args:
        moment (datetime): Timezone-aware or naive UTC datetime.
        bucket (Bucket): ``hour`` or ``day``.

    Returns:
        datetime: Naive UTC bucket start.
    """
    if moment.tzinfo is not None:
        moment = moment.astimezone(UTC).replace(tzinfo=None)
    moment = moment.replace(minute=0, second=0, microsecond=0)
    return moment.replace(hour=0) if bucket == "day" else moment


def _as_naive_utc(value: Any) -> datetime:
    """Normalizes a bucket value returned by either dialect into a naive UTC datetime.

    Args:
        value (Any): ``datetime`` from PostgreSQL or ``YYYY-MM-DD HH:MM:SS`` from SQLite.

    Returns:
        datetime: Naive UTC datetime.
    """
    if isinstance(value, datetime):
        return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
    return datetime.fromisoformat(str(value))


def get_timeseries(
    db: Session,
    workspace_id: str,
    window: TimeRange,
    bucket: Bucket,
    scope: UsageScope = WORKSPACE_SCOPE,
) -> list[dict[str, Any]]:
    """Aggregates calls, tokens, cost, and errors per time bucket.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        bucket (Bucket): Bucket granularity.
        scope (UsageScope, optional): User or group narrowing. Defaults to the workspace.

    Returns:
        list[dict[str, Any]]: Every bucket of the window in chronological order, with
        zero values for buckets without calls so charts keep a stable time axis.
    """
    bucket_expr = _bucket_expression(db, bucket).label("bucket_start")
    rows = db.execute(
        select(
            bucket_expr,
            func.count(LlmCall.id),
            func.coalesce(func.sum(LlmCall.input_tokens), 0),
            func.coalesce(func.sum(LlmCall.output_tokens), 0),
            func.coalesce(func.sum(LlmCall.cost_usd), 0),
            func.coalesce(func.sum(case((LlmCall.status == "error", 1), else_=0)), 0),
        )
        .where(_calls_scope(workspace_id, window, scope))
        .group_by(bucket_expr)
    ).all()
    by_bucket = {_as_naive_utc(r[0]): r for r in rows}

    step = timedelta(hours=1) if bucket == "hour" else timedelta(days=1)
    cursor = _truncate_utc(window.start, bucket)
    last = _truncate_utc(window.end, bucket)
    points: list[dict[str, Any]] = []
    while cursor <= last:
        r = by_bucket.get(cursor)
        points.append(
            {
                "bucket_start": f"{cursor.isoformat()}Z",
                "calls": int(r[1]) if r else 0,
                "input_tokens": int(r[2]) if r else 0,
                "output_tokens": int(r[3]) if r else 0,
                "cost_usd": _money(r[4]) if r else 0.0,
                "errors": int(r[5]) if r else 0,
            }
        )
        cursor += step
    return points


def _call_breakdown(
    db: Session,
    workspace_id: str,
    window: TimeRange,
    dimension: Dimension,
    scope: UsageScope,
) -> list[dict[str, Any]]:
    """Groups ``llm_calls`` by model, agent, call kind, or user.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        dimension (Dimension): ``model``, ``agent``, ``kind`` or ``user``.
        scope (UsageScope): User or group narrowing.

    Returns:
        list[dict[str, Any]]: Groups ordered by descending cost, tokens, then call count.
    """
    if dimension == "model":
        # [Identity] Group by provider configuration so two providers serving the same model
        # name stay separate; the current custom name labels them
        key_cols: tuple[Any, ...] = (
            LlmCall.model,
            LlmCall.provider_config_id,
            LlmCall.provider_id,
            WorkspaceProviderConfig.custom_name,
        )
    elif dimension == "agent":
        key_cols = (LlmCall.agent_id, Agent.name)
    elif dimension == "user":
        key_cols = (LlmCall.user_id, User.full_name, User.email)
    else:
        key_cols = (LlmCall.kind,)

    stmt: Select[Any] = select(
        *key_cols,
        func.count(LlmCall.id),
        func.coalesce(func.sum(LlmCall.input_tokens + LlmCall.output_tokens), 0),
        func.coalesce(func.sum(LlmCall.cost_usd), 0),
        func.coalesce(func.avg(LlmCall.latency_ms), 0),
        func.coalesce(func.sum(case((LlmCall.status == "error", 1), else_=0)), 0),
        # [History] Name snapshot used when the provider configuration was deleted
        func.max(LlmCall.provider_name),
    ).where(_calls_scope(workspace_id, window, scope))
    if dimension == "model":
        stmt = stmt.outerjoin(
            WorkspaceProviderConfig,
            and_(
                WorkspaceProviderConfig.id == LlmCall.provider_config_id,
                WorkspaceProviderConfig.workspace_id == workspace_id,
            ),
        )
    if dimension == "user":
        stmt = stmt.outerjoin(User, User.id == LlmCall.user_id)
    if dimension == "agent":
        # [Isolation] Join on workspace too so a foreign agent id can never leak a name
        stmt = stmt.outerjoin(
            Agent, and_(Agent.id == LlmCall.agent_id, Agent.workspace_id == workspace_id)
        )
    rows = db.execute(stmt.group_by(*key_cols)).all()

    width = len(key_cols)
    results: list[dict[str, Any]] = []
    for r in rows:
        if dimension == "model":
            provider_label = r[3] or r[width + 5] or r[2]
            key, label, sub = f"{r[0]}|{r[1] or r[2]}", r[0], provider_label
        elif dimension == "agent":
            key, label, sub = r[0], r[1] or ("Deleted agent" if r[0] else "No agent"), None
        elif dimension == "user":
            # [Attribution] Calls without a user come from deleted accounts or system jobs
            fallback = "Deleted user" if r[0] else "No user"
            key, label, sub = r[0], r[1] or r[2] or fallback, r[2] if r[1] else None
        else:
            key, label, sub = r[0], r[0], None
        results.append(
            {
                "key": key or "none",
                "label": label or "Unknown",
                "sublabel": sub,
                "calls": int(r[width]),
                "tokens": int(r[width + 1]),
                "cost_usd": _money(r[width + 2]),
                "avg_latency_ms": round(float(r[width + 3] or 0)),
                "errors": int(r[width + 4]),
            }
        )
    # [Ranking] Tokens break cost ties so unpriced models still rank by real consumption
    results.sort(key=lambda g: (g["cost_usd"], g["tokens"], g["calls"]), reverse=True)
    return results


def _tool_breakdown(
    db: Session, workspace_id: str, window: TimeRange, scope: UsageScope
) -> list[dict[str, Any]]:
    """Groups tool spans by tool name to surface slow or failing tools.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        scope (UsageScope): User or group narrowing.

    Returns:
        list[dict[str, Any]]: Groups ordered by descending average latency.
    """
    span_filters: list[ColumnElement[bool]] = [
        TraceSpan.workspace_id == workspace_id,
        TraceSpan.kind == "tool",
        TraceSpan.started_at >= window.start,
        TraceSpan.started_at < window.end,
    ]
    if scope.is_filtered:
        # [Attribution] Spans carry no user; scope them through the traces of matching calls
        span_filters.append(
            TraceSpan.trace_id.in_(
                select(LlmCall.trace_id).where(
                    _calls_scope(workspace_id, window, scope), LlmCall.trace_id.is_not(None)
                )
            )
        )
    rows = db.execute(
        select(
            TraceSpan.name,
            func.count(TraceSpan.span_id),
            func.coalesce(func.avg(TraceSpan.duration_ms), 0),
            func.coalesce(func.sum(case((TraceSpan.status == "error", 1), else_=0)), 0),
        )
        .where(*span_filters)
        .group_by(TraceSpan.name)
    ).all()
    results = [
        {
            "key": name,
            "label": name.removeprefix("execute_tool "),
            "sublabel": None,
            "calls": int(count),
            "tokens": 0,
            "cost_usd": 0.0,
            "avg_latency_ms": round(float(avg or 0)),
            "errors": int(errors),
        }
        for name, count, avg, errors in rows
    ]
    results.sort(key=lambda g: g["avg_latency_ms"], reverse=True)
    return results


def get_breakdown(
    db: Session,
    workspace_id: str,
    window: TimeRange,
    dimension: Dimension,
    scope: UsageScope = WORKSPACE_SCOPE,
) -> list[dict[str, Any]]:
    """Returns grouped usage for the requested dimension.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        dimension (Dimension): Grouping dimension.
        scope (UsageScope, optional): User or group narrowing. Defaults to the workspace.

    Returns:
        list[dict[str, Any]]: Grouped rows.
    """
    if dimension == "tool":
        return _tool_breakdown(db, workspace_id, window, scope)
    return _call_breakdown(db, workspace_id, window, dimension, scope)


def list_calls(
    db: Session,
    workspace_id: str,
    window: TimeRange,
    limit: int,
    offset: int,
    status: str | None = None,
    agent_id: str | None = None,
    scope: UsageScope = WORKSPACE_SCOPE,
) -> tuple[int, list[dict[str, Any]]]:
    """Lists individual LLM calls, newest first.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        window (TimeRange): Query window.
        limit (int): Page size.
        offset (int): Page offset.
        status (str | None, optional): Optional status filter. Defaults to None.
        agent_id (str | None, optional): Optional agent filter. Defaults to None.
        scope (UsageScope, optional): User or group narrowing. Defaults to the workspace.

    Returns:
        tuple[int, list[dict[str, Any]]]: Total matching count and the requested page.
    """
    filters: list[ColumnElement[bool]] = [_calls_scope(workspace_id, window, scope)]
    if status:
        filters.append(LlmCall.status == status)
    if agent_id:
        filters.append(LlmCall.agent_id == agent_id)

    total = int(db.scalar(select(func.count(LlmCall.id)).where(*filters)) or 0)
    rows = db.execute(
        select(LlmCall, Agent.name, User.full_name, User.email, WorkspaceProviderConfig.custom_name)
        .outerjoin(Agent, and_(Agent.id == LlmCall.agent_id, Agent.workspace_id == workspace_id))
        .outerjoin(
            WorkspaceProviderConfig,
            and_(
                WorkspaceProviderConfig.id == LlmCall.provider_config_id,
                WorkspaceProviderConfig.workspace_id == workspace_id,
            ),
        )
        .outerjoin(User, User.id == LlmCall.user_id)
        .where(*filters)
        .order_by(LlmCall.started_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    items = [
        {
            "id": call.id,
            "started_at": call.started_at.isoformat(),
            "kind": call.kind,
            "provider_id": call.provider_id,
            "provider_name": custom_name or call.provider_name or call.provider_id,
            "model": call.model,
            "agent_id": call.agent_id,
            "agent_name": agent_name,
            "user_id": call.user_id,
            "user_name": user_name or user_email,
            "session_id": call.session_id,
            "trace_id": call.trace_id,
            "status": call.status,
            "error_type": call.error_type,
            "input_tokens": call.input_tokens,
            "output_tokens": call.output_tokens,
            "cached_input_tokens": call.cached_input_tokens,
            "reasoning_tokens": call.reasoning_tokens,
            "usage_estimated": call.usage_estimated,
            "cost_usd": _money(call.cost_usd) if call.cost_usd is not None else None,
            "latency_ms": call.latency_ms,
            "ttft_ms": call.ttft_ms,
        }
        for call, agent_name, user_name, user_email, custom_name in rows
    ]
    return total, items


def get_trace(db: Session, workspace_id: str, trace_id: str) -> list[dict[str, Any]]:
    """Returns the spans of one trace ordered by start time for the waterfall view.

    Args:
        db (Session): Active database session.
        workspace_id (str): Authenticated workspace UUID.
        trace_id (str): Hex trace identifier.

    Returns:
        list[dict[str, Any]]: Spans of the trace; empty when the trace belongs to another
        workspace or does not exist.
    """
    spans = db.scalars(
        select(TraceSpan)
        .where(TraceSpan.workspace_id == workspace_id, TraceSpan.trace_id == trace_id)
        .order_by(TraceSpan.started_at)
    ).all()
    return [
        {
            "span_id": s.span_id,
            "parent_span_id": s.parent_span_id,
            "kind": s.kind,
            "name": s.name,
            "status": s.status,
            "started_at": s.started_at.isoformat(),
            "duration_ms": s.duration_ms,
            "attributes": s.attributes,
        }
        for s in spans
    ]
