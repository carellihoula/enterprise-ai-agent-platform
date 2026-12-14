"""Reads a workspace's audit log: filters, pages, actor names and exports.

The list and the export share the same filters, so a download contains exactly what the
administrator was looking at.
"""

import csv
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, or_
from sqlalchemy.orm import Query, Session

from app.core.errors import DomainError
from app.models.auth import AuditLog, User

EXPORT_MAX_ROWS = 50_000
_EXPORT_BATCH = 1_000
EXPORT_COLUMNS = (
    "created_at",
    "action",
    "actor_user_id",
    "actor_email",
    "actor_name",
    "resource_type",
    "resource_id",
    "ip_address",
    "metadata",
)


@dataclass(frozen=True)
class AuditFilters:
    """What to show from the audit log.

    Attributes:
        action (str | None): Exact action, or a family such as ``agent`` for every ``agent.*``.
        actor_user_id (str | None): Only this person's actions.
        since (datetime | None): Events at or after this time.
        until (datetime | None): Events before this time.
    """

    action: str | None = None
    actor_user_id: str | None = None
    since: datetime | None = None
    until: datetime | None = None


@dataclass(frozen=True)
class Actor:
    """Who did an action, as shown to administrators.

    Attributes:
        name (str | None): Full name, when set.
        email (str): Email address.
    """

    name: str | None
    email: str


def filtered_query(db: Session, workspace_id: str, filters: AuditFilters) -> Query[AuditLog]:
    """Builds the newest-first query of a workspace's events matching the filters.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace whose events are read.
        filters (AuditFilters): Filters to apply.

    Returns:
        Query[AuditLog]: Events ordered newest first, ties broken by id.
    """
    query = db.query(AuditLog).filter(AuditLog.workspace_id == workspace_id)
    if filters.action:
        # [Families] "agent" matches agent.create, agent.version.publish...
        query = query.filter(
            or_(AuditLog.action == filters.action, AuditLog.action.like(f"{filters.action}.%"))
        )
    if filters.actor_user_id:
        query = query.filter(AuditLog.actor_user_id == filters.actor_user_id)
    if filters.since:
        query = query.filter(AuditLog.created_at >= filters.since)
    if filters.until:
        query = query.filter(AuditLog.created_at < filters.until)
    return query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())


def encode_cursor(entry: AuditLog) -> str:
    """Turns the last event of a page into the cursor of the next one.

    Args:
        entry (AuditLog): Last event shown.

    Returns:
        str: Opaque cursor.
    """
    return f"{entry.created_at.isoformat()}|{entry.id}"


def after_cursor(query: Query[AuditLog], cursor: str) -> Query[AuditLog]:
    """Continues a newest-first listing after the event a cursor points at.

    Args:
        query (Query[AuditLog]): Ordered events.
        cursor (str): Cursor from the previous page.

    Returns:
        Query[AuditLog]: Older events only.

    Raises:
        DomainError: 422 for a malformed cursor.
    """
    stamp, _, entry_id = cursor.partition("|")
    try:
        created_at = datetime.fromisoformat(stamp)
    except ValueError as exc:
        raise DomainError("Invalid page cursor.", status_code=422) from exc
    # [Keyset Paging] Stable under new events, unlike offsets
    return query.filter(
        or_(
            AuditLog.created_at < created_at,
            and_(AuditLog.created_at == created_at, AuditLog.id < entry_id),
        )
    )


def actors_for(db: Session, user_ids: set[str]) -> dict[str, Actor]:
    """Looks up the names and emails of the people behind events.

    Args:
        db (Session): Database session.
        user_ids (set[str]): Actor ids.

    Returns:
        dict[str, Actor]: Actors by id; deleted accounts are absent.
    """
    if not user_ids:
        return {}
    rows = db.query(User.id, User.full_name, User.email).filter(User.id.in_(user_ids)).all()
    return {uid: Actor(name=name, email=email) for uid, name, email in rows}


def workspace_actors(db: Session, workspace_id: str) -> list[tuple[str, Actor]]:
    """Lists everyone who appears as an actor in a workspace's log, for the person filter.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace.

    Returns:
        list[tuple[str, Actor]]: Actor ids with their names, sorted by name or email.
    """
    ids = {
        uid
        for (uid,) in db.query(AuditLog.actor_user_id)
        .filter(AuditLog.workspace_id == workspace_id, AuditLog.actor_user_id.is_not(None))
        .distinct()
        if uid
    }
    actors = actors_for(db, ids)
    return sorted(actors.items(), key=lambda item: (item[1].name or item[1].email).lower())


def _export_rows(db: Session, query: Query[AuditLog]) -> Iterator[dict[str, Any]]:
    """Yields export rows in batches, so a large log is never loaded at once.

    Args:
        db (Session): Database session.
        query (Query[AuditLog]): Filtered, ordered events.

    Yields:
        dict[str, Any]: One flat row per event.
    """
    for batch_start in range(0, EXPORT_MAX_ROWS, _EXPORT_BATCH):
        batch = query.offset(batch_start).limit(_EXPORT_BATCH).all()
        if not batch:
            return
        actors = actors_for(db, {e.actor_user_id for e in batch if e.actor_user_id})
        for entry in batch:
            actor = actors.get(entry.actor_user_id or "")
            yield {
                "created_at": entry.created_at.isoformat(),
                "action": entry.action,
                "actor_user_id": entry.actor_user_id or "",
                "actor_email": actor.email if actor else "",
                "actor_name": (actor.name or "") if actor else "",
                "resource_type": entry.resource_type or "",
                "resource_id": entry.resource_id or "",
                "ip_address": entry.ip_address or "",
                "metadata": entry.metadata_json or {},
            }
        if len(batch) < _EXPORT_BATCH:
            return


def export_csv(db: Session, query: Query[AuditLog]) -> Iterator[str]:
    """Streams events as CSV, metadata as a JSON column.

    Args:
        db (Session): Database session.
        query (Query[AuditLog]): Filtered, ordered events.

    Yields:
        str: CSV text, header first.
    """
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_COLUMNS)
    writer.writeheader()
    for row in _export_rows(db, query):
        row["metadata"] = json.dumps(row["metadata"], ensure_ascii=False, default=str)
        # [Formula Injection] A cell starting with = + - @ would run as a formula in Excel
        for key, value in row.items():
            if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
                row[key] = f"'{value}"
        writer.writerow(row)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)
    yield buffer.getvalue()


def export_json(db: Session, query: Query[AuditLog]) -> Iterator[str]:
    """Streams events as one JSON array.

    Args:
        db (Session): Database session.
        query (Query[AuditLog]): Filtered, ordered events.

    Yields:
        str: Pieces of the JSON document.
    """
    yield "["
    for index, row in enumerate(_export_rows(db, query)):
        yield ("," if index else "") + json.dumps(row, ensure_ascii=False, default=str)
    yield "]"
