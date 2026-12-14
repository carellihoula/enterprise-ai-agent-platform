"""Permanently deletes a deactivated account, for when a company is done with someone.

Deletion comes after deactivation: by then every way in is closed and running agents are
stopped. Deleting then removes what is personal to the account (its conversations, files,
memories and the workspaces only it uses) and keeps the company's work: shared agents, skills,
knowledge bases and MCP servers go to each workspace's administrator, and a shared workspace it
owns goes to that workspace's longest-standing active admin. Usage figures and the audit log
stay, without the account.
"""

from dataclasses import dataclass

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.errors import DomainError
from app.models.auth import User, Workspace, WorkspaceMember
from app.models.entities import AgentMemory, ChatAttachment, ConversationSession
from app.models.knowledge import KnowledgeBase
from app.models.runs import AgentRun, ToolApproval
from app.services.account_lifecycle import _successor, _transfer_work
from app.services.knowledge.ingestion import purge_knowledge_base
from app.services.storage_service import get_storage_backend


@dataclass(frozen=True)
class DeletionSummary:
    """What deleting an account removed and handed over.

    Attributes:
        email (str): Address of the deleted account, for the confirmation shown.
        workspaces_deleted (int): Workspaces only this account used, deleted with it.
        workspaces_transferred (int): Shared workspaces it owned, now owned by an admin.
        conversations_deleted (int): Its conversations.
        items_transferred (int): Agents, skills, knowledge bases and MCP servers handed over.
    """

    email: str
    workspaces_deleted: int
    workspaces_transferred: int
    conversations_deleted: int
    items_transferred: int


def _plan_owned_workspaces(
    db: Session, user_id: str
) -> tuple[list[Workspace], list[tuple[Workspace, str]]]:
    """Sorts the workspaces an account owns into those to delete and those to hand over.

    Args:
        db (Session): Database session.
        user_id (str): Account being deleted.

    Returns:
        tuple[list[Workspace], list[tuple[Workspace, str]]]: Workspaces nobody else uses, and
            shared workspaces with the admin who takes them over.

    Raises:
        DomainError: 400 when a shared workspace has no other active owner or admin.
    """
    to_delete: list[Workspace] = []
    to_transfer: list[tuple[Workspace, str]] = []
    for workspace in db.query(Workspace).filter(Workspace.owner_id == user_id).all():
        others = (
            db.query(WorkspaceMember.id)
            .filter(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id != user_id,
            )
            .count()
        )
        if not others:
            to_delete.append(workspace)
            continue
        successor = _successor(db, workspace.id, user_id)
        # [Data Safety] Deleting the owner would cascade to the whole workspace and its members' work
        if successor is None:
            raise DomainError(
                f"This person owns the workspace “{workspace.name}”, used by others. "
                "Make another member its owner or admin first.",
                status_code=400,
            )
        to_transfer.append((workspace, successor))
    return to_delete, to_transfer


def _attachment_keys(db: Session, user_id: str, workspace_ids: list[str]) -> set[str]:
    """Collects the stored files that go with the account, before rows cascade away.

    Args:
        db (Session): Database session.
        user_id (str): Account being deleted.
        workspace_ids (list[str]): Workspaces deleted with it.

    Returns:
        set[str]: Storage keys of its chat attachments.
    """
    session_ids = db.query(ConversationSession.id).filter(ConversationSession.user_id == user_id)
    conditions = [ChatAttachment.user_id == user_id, ChatAttachment.session_id.in_(session_ids)]
    if workspace_ids:
        conditions.append(ChatAttachment.workspace_id.in_(workspace_ids))
    rows = (
        db.query(ChatAttachment.storage_path)
        .filter(ChatAttachment.storage_path.is_not(None), or_(*conditions))
        .all()
    )
    return {path for (path,) in rows if path}


def delete_account(
    db: Session,
    user_id: str,
    *,
    actor_user_id: str,
    actor_workspace_id: str | None,
    actor_is_superadmin: bool,
    ip_address: str | None,
) -> DeletionSummary:
    """Deletes a deactivated account for good, keeping the company's work.

    Args:
        db (Session): Database session.
        user_id (str): Account to delete.
        actor_user_id (str): Administrator doing it.
        actor_workspace_id (str | None): Administrator's workspace, where the audit entry shows.
        actor_is_superadmin (bool): Whether the administrator operates the platform.
        ip_address (str | None): Administrator's address, for the audit log.

    Returns:
        DeletionSummary: What was removed and handed over.

    Raises:
        DomainError: 404 for an unknown account; 400 for one's own account, an active account,
            or a shared workspace nobody can take over; 403 for an operator account.
    """
    user = db.get(User, user_id)
    if user is None:
        raise DomainError("Account not found.", status_code=404)
    if user.id == actor_user_id:
        raise DomainError("You cannot delete your own account.", status_code=400)
    # [Two Steps] Deactivation first cuts sessions, keys and runs, and gives a chance to undo
    if user.is_active:
        raise DomainError("Deactivate the account before deleting it.", status_code=400)
    if user.is_superadmin and not actor_is_superadmin:
        raise DomainError("Only the platform operator can delete this account.", status_code=403)

    to_delete, to_transfer = _plan_owned_workspaces(db, user.id)
    for workspace, successor_id in to_transfer:
        workspace.owner_id = successor_id
        db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace.id,
            WorkspaceMember.user_id == successor_id,
        ).update({"role": "owner"}, synchronize_session=False)
    transferred, _kept, successors = _transfer_work(db, user.id)

    deleted_ids = [workspace.id for workspace in to_delete]
    storage_keys = _attachment_keys(db, user.id, deleted_ids)
    conversations = (
        db.query(ConversationSession.id).filter(ConversationSession.user_id == user.id).count()
    )
    # [Purge] Knowledge files, indexes and spreadsheet tables live outside the cascading rows
    if deleted_ids:
        for kb in db.query(KnowledgeBase).filter(KnowledgeBase.workspace_id.in_(deleted_ids)):
            purge_knowledge_base(db, kb)
    # [Privacy] Memories about the person must not survive in shared agents
    db.query(AgentMemory).filter(AgentMemory.user_id == user.id).delete(synchronize_session=False)
    # [Anonymize] These rows have no foreign key, so nothing would clear the dangling id
    db.query(AgentRun).filter(AgentRun.user_id == user.id).update(
        {"user_id": None}, synchronize_session=False
    )
    db.query(ToolApproval).filter(ToolApproval.user_id == user.id).update(
        {"user_id": None}, synchronize_session=False
    )
    for workspace in to_delete:
        db.delete(workspace)
    db.flush()

    email = user.email
    record_audit_event(
        db=db,
        action="instance.user_delete",
        workspace_id=actor_workspace_id,
        actor_user_id=actor_user_id,
        resource_type="user",
        resource_id=user.id,
        metadata={
            "email": email,
            "workspaces_deleted": len(to_delete),
            "workspaces_transferred": {ws.id: owner for ws, owner in to_transfer},
            "conversations_deleted": conversations,
            "items_transferred": transferred,
            "successors": successors,
        },
        ip_address=ip_address,
    )
    db.delete(user)
    db.commit()

    # [Ordering] Files go only once the rows are gone, so a failed commit leaves nothing broken
    storage = get_storage_backend()
    for key in storage_keys:
        storage.delete(key)
    return DeletionSummary(
        email=email,
        workspaces_deleted=len(to_delete),
        workspaces_transferred=len(to_transfer),
        conversations_deleted=conversations,
        items_transferred=transferred,
    )
