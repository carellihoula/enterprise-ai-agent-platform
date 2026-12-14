"""Deactivates and reactivates accounts, and removes people from a workspace, when they leave.

Deactivating an account cuts every way in at once: sign-in (password and single sign-on), open
sessions, API keys and running agents. The account and its data are kept, so it can be
reactivated, and the audit log keeps who did what.

Removing someone from a workspace is the same cut, limited to that workspace: on SaaS the account
belongs to the person and may serve other workspaces, so a company administrator offboards them
from the company without touching the rest of their account.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.cache import auth_cache
from app.core.errors import DomainError
from app.models.auth import (
    ApiKey,
    RefreshToken,
    User,
    Workspace,
    WorkspaceGroup,
    WorkspaceGroupMember,
    WorkspaceMember,
)
from app.models.entities import Agent, McpServer
from app.models.knowledge import KnowledgeBase
from app.models.runs import AgentRun
from app.models.skills import Skill
from app.services.admin_rights import instance_admin_ids
from app.services.agent_runs import RUNNING, request_cancel


@dataclass(frozen=True)
class DeactivationSummary:
    """What a deactivation cut off.

    Attributes:
        sessions_closed (int): Signed-in sessions that were ended.
        api_keys_revoked (int): API keys that stopped working.
        runs_stopped (int): Agent runs that were stopped.
        items_transferred (int): Agents, skills, knowledge bases and MCP servers handed over
            to a workspace administrator.
        items_kept (int): Items left with the account, in workspaces without another active
            administrator (such as its personal workspace).
    """

    sessions_closed: int
    api_keys_revoked: int
    runs_stopped: int
    items_transferred: int = 0
    items_kept: int = 0


# [Ownership] Resources whose creator may edit them; they follow the person's work, not the person
_OWNED_MODELS: tuple[Any, ...] = (
    Agent,
    Skill,
    KnowledgeBase,
    McpServer,
)


def _account(db: Session, user_id: str) -> User:
    """Loads an account.

    Args:
        db (Session): Database session.
        user_id (str): Account UUID.

    Returns:
        User: The account.

    Raises:
        DomainError: 404 when the account does not exist.
    """
    user = db.get(User, user_id)
    if user is None:
        raise DomainError("Account not found.", status_code=404)
    return user


def _successor(db: Session, workspace_id: str, leaver_id: str) -> str | None:
    """Picks who takes over a leaver's work in a workspace.

    The workspace owner when active, otherwise its longest-standing active owner or admin.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace of the work.
        leaver_id (str): Account being deactivated.

    Returns:
        str | None: The successor's user id, or None when nobody else administers the workspace.
    """
    workspace = db.get(Workspace, workspace_id)
    if workspace is not None and workspace.owner_id != leaver_id:
        owner = db.get(User, workspace.owner_id)
        if owner is not None and owner.is_active:
            return owner.id
    row = (
        db.query(WorkspaceMember.user_id)
        .join(User, User.id == WorkspaceMember.user_id)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.role.in_(("owner", "admin")),
            WorkspaceMember.user_id != leaver_id,
            User.is_active.is_(True),
        )
        .order_by(WorkspaceMember.joined_at.asc())
        .first()
    )
    return row[0] if row else None


def _transfer_work(
    db: Session, leaver_id: str, workspace_id: str | None = None
) -> tuple[int, int, dict[str, str]]:
    """Hands the leaver's agents, skills, knowledge bases and MCP servers to each workspace's
    administrator.

    Args:
        db (Session): Database session.
        leaver_id (str): Account leaving.
        workspace_id (str | None, optional): Only this workspace's items. Defaults to None (all).

    Returns:
        tuple[int, int, dict[str, str]]: Items transferred, items kept, and the successor
            chosen per workspace.
    """
    transferred = kept = 0
    successors: dict[str, str] = {}
    for model in _OWNED_MODELS:
        query = db.query(model).filter(model.created_by == leaver_id)
        if workspace_id is not None:
            query = query.filter(model.workspace_id == workspace_id)
        rows = query.all()
        for row in rows:
            ws_id = row.workspace_id
            if ws_id is None:
                kept += 1
                continue
            if ws_id not in successors:
                successor = _successor(db, ws_id, leaver_id)
                successors[ws_id] = successor or ""
            if successors[ws_id]:
                row.created_by = successors[ws_id]
                transferred += 1
            else:
                kept += 1
    return transferred, kept, {ws: uid for ws, uid in successors.items() if uid}


def deactivate_account(
    db: Session,
    user_id: str,
    *,
    actor_user_id: str | None,
    actor_workspace_id: str | None,
    ip_address: str | None,
    transfer_work: bool = True,
) -> DeactivationSummary:
    """Blocks an account and ends everything it has open.

    Args:
        db (Session): Database session.
        user_id (str): Account to deactivate.
        actor_user_id (str | None): Instance administrator doing it, or None for the company
            directory (SCIM).
        actor_workspace_id (str | None): Administrator's workspace, where the audit entry shows.
        ip_address (str | None): Administrator's address, for the audit log.
        transfer_work (bool, optional): Hand their agents, skills, knowledge bases and MCP
            servers to each workspace's administrator. Defaults to True.

    Returns:
        DeactivationSummary: Sessions, API keys and runs that were cut off, and the work
            handed over.

    Raises:
        DomainError: 404 for an unknown account, 400 for one's own account or the last
            active administrator.
    """
    user = _account(db, user_id)
    if actor_user_id is not None and user.id == actor_user_id:
        raise DomainError("You cannot deactivate your own account.", status_code=400)
    admins = instance_admin_ids(db)
    if user.id in admins:
        if not admins - {user.id}:
            raise DomainError(
                "This is the last active administrator of the instance.", status_code=400
            )

    now = datetime.now(UTC)
    user.is_active = False
    # [Instant Revocation] Access tokens carry this version: older ones stop working at once
    user.token_version += 1
    sessions_closed = (
        db.query(RefreshToken)
        .filter(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .update({"revoked_at": now}, synchronize_session=False)
    )
    keys = db.query(ApiKey).filter(ApiKey.user_id == user.id, ApiKey.revoked_at.is_(None)).all()
    for key in keys:
        key.revoked_at = now
    run_ids = [
        run_id
        for (run_id,) in db.query(AgentRun.id).filter(
            AgentRun.user_id == user.id, AgentRun.status == RUNNING
        )
    ]
    transferred, kept, successors = _transfer_work(db, user.id) if transfer_work else (0, 0, {})
    workspace_ids = [
        ws_id
        for (ws_id,) in db.query(WorkspaceMember.workspace_id).filter(
            WorkspaceMember.user_id == user.id
        )
    ]
    record_audit_event(
        db=db,
        action="instance.user_deactivate",
        workspace_id=actor_workspace_id,
        actor_user_id=actor_user_id,
        resource_type="user",
        resource_id=user.id,
        metadata={
            "email": user.email,
            "sessions_closed": sessions_closed,
            "api_keys_revoked": len(keys),
            "runs_stopped": len(run_ids),
            "items_transferred": transferred,
            "successors": successors,
        },
        ip_address=ip_address,
    )
    db.commit()

    # [Cache Coherence] Cached permissions would otherwise keep the account usable for a minute
    for ws_id in workspace_ids:
        auth_cache.invalidate_auth_context(user.id, ws_id)
    for key in keys:
        auth_cache.invalidate_api_key(key.key_hash)
    for run_id in run_ids:
        request_cancel(run_id)
    return DeactivationSummary(
        sessions_closed=sessions_closed,
        api_keys_revoked=len(keys),
        runs_stopped=len(run_ids),
        items_transferred=transferred,
        items_kept=kept,
    )


def reactivate_account(
    db: Session,
    user_id: str,
    *,
    actor_user_id: str | None,
    actor_workspace_id: str | None,
    ip_address: str | None,
) -> User:
    """Lets a deactivated account sign in again.

    Its former sessions and API keys stay revoked: the person signs in again and creates new
    keys.

    Args:
        db (Session): Database session.
        user_id (str): Account to reactivate.
        actor_user_id (str | None): Instance administrator doing it, or None for the company
            directory (SCIM).
        actor_workspace_id (str | None): Administrator's workspace, where the audit entry shows.
        ip_address (str | None): Administrator's address, for the audit log.

    Returns:
        User: The reactivated account.

    Raises:
        DomainError: 404 for an unknown account.
    """
    user = _account(db, user_id)
    if not user.is_active:
        user.is_active = True
        record_audit_event(
            db=db,
            action="instance.user_reactivate",
            workspace_id=actor_workspace_id,
            actor_user_id=actor_user_id,
            resource_type="user",
            resource_id=user.id,
            metadata={"email": user.email},
            ip_address=ip_address,
        )
        db.commit()
    return user


@dataclass(frozen=True)
class RemovalSummary:
    """What removing someone from a workspace cut off.

    Attributes:
        api_keys_revoked (int): Their API keys for this workspace.
        runs_stopped (int): Their agent runs in this workspace.
        items_transferred (int): Agents, skills, knowledge bases and MCP servers handed over.
        items_kept (int): Items left with them, when nobody else administers the workspace.
    """

    api_keys_revoked: int
    runs_stopped: int
    items_transferred: int
    items_kept: int


def remove_from_workspace(
    db: Session,
    workspace_id: str,
    user_id: str,
    *,
    actor_user_id: str,
    ip_address: str | None,
) -> RemovalSummary:
    """Takes someone out of a workspace, as when they leave the company that owns it.

    Their access to the workspace ends at once: membership and groups, API keys for this
    workspace, running agents. Their work in it goes to the workspace owner (or an active
    admin). Their account and their other workspaces are untouched.

    Args:
        db (Session): Database session.
        workspace_id (str): The workspace.
        user_id (str): Person to remove.
        actor_user_id (str): Administrator removing them.
        ip_address (str | None): Actor's IP address.

    Returns:
        RemovalSummary: What was cut off and handed over.

    Raises:
        DomainError: 404 when they are not a member, 400 for the sole owner.
    """
    member = (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id)
        .first()
    )
    if member is None:
        raise DomainError("Workspace member not found.", status_code=404)
    if member.role == "owner":
        owners = (
            db.query(WorkspaceMember)
            .filter(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.role == "owner")
            .count()
        )
        if owners <= 1:
            raise DomainError("Cannot remove the sole owner of a workspace.", status_code=400)

    now = datetime.now(UTC)
    keys = (
        db.query(ApiKey)
        .filter(
            ApiKey.workspace_id == workspace_id,
            ApiKey.user_id == user_id,
            ApiKey.revoked_at.is_(None),
        )
        .all()
    )
    for key in keys:
        key.revoked_at = now
    run_ids = [
        run_id
        for (run_id,) in db.query(AgentRun.id).filter(
            AgentRun.workspace_id == workspace_id,
            AgentRun.user_id == user_id,
            AgentRun.status == RUNNING,
        )
    ]
    transferred, kept, successors = _transfer_work(db, user_id, workspace_id)
    group_ids = db.query(WorkspaceGroup.id).filter(WorkspaceGroup.workspace_id == workspace_id)
    db.query(WorkspaceGroupMember).filter(
        WorkspaceGroupMember.user_id == user_id, WorkspaceGroupMember.group_id.in_(group_ids)
    ).delete(synchronize_session=False)
    removed = db.get(User, user_id)
    db.delete(member)
    record_audit_event(
        db=db,
        action="member.remove",
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        resource_type="user",
        resource_id=user_id,
        metadata={
            "email": removed.email if removed is not None else None,
            "api_keys_revoked": len(keys),
            "runs_stopped": len(run_ids),
            "items_transferred": transferred,
            "successor": successors.get(workspace_id),
        },
        ip_address=ip_address,
    )
    db.commit()

    # [Cache Coherence] Cached permissions and keys would otherwise work for a while longer
    auth_cache.invalidate_auth_context(user_id, workspace_id)
    for key in keys:
        auth_cache.invalidate_api_key(key.key_hash)
    for run_id in run_ids:
        request_cancel(run_id)
    return RemovalSummary(
        api_keys_revoked=len(keys),
        runs_stopped=len(run_ids),
        items_transferred=transferred,
        items_kept=kept,
    )
