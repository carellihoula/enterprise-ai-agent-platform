"""Decides who administers the instance, and tells administrators when that changes.

Two kinds of people administer the instance settings (single sign-on, email server, directory
provisioning, accounts):

- the platform operator, flagged ``is_superadmin`` on their account (the SaaS creator);
- on a self-hosted install, the owners and admins of the company's organization workspace.
  Being a company administrator is a role in that workspace, named in Members & Roles, not a
  property of the account: on the SaaS a person can be admin in one company and a plain
  member elsewhere.
"""

import logging

from sqlalchemy.orm import Session

from app.models.auth import User, Workspace, WorkspaceMember
from app.services.email_service import send_email
from app.services.instance import instance_organization

logger = logging.getLogger(__name__)

ADMIN_ROLES = ("owner", "admin")


def instance_admin_ids(db: Session) -> set[str]:
    """Lists the active accounts that administer the instance.

    Args:
        db (Session): Database session.

    Returns:
        set[str]: Account ids of the operator(s) and, on a self-hosted install, of the
            organization's active owners and admins.
    """
    ids = {
        uid
        for (uid,) in db.query(User.id).filter(
            User.is_superadmin.is_(True), User.is_active.is_(True)
        )
    }
    organization = instance_organization(db)
    if organization is not None:
        ids |= {
            uid
            for (uid,) in db.query(WorkspaceMember.user_id)
            .join(User, User.id == WorkspaceMember.user_id)
            .filter(
                WorkspaceMember.workspace_id == organization.id,
                WorkspaceMember.role.in_(ADMIN_ROLES),
                User.is_active.is_(True),
            )
        }
    return ids


def is_instance_admin(db: Session, user_id: str, is_superadmin: bool) -> bool:
    """Tells whether an account administers the instance.

    Args:
        db (Session): Database session.
        user_id (str): Account UUID.
        is_superadmin (bool): The account's operator flag.

    Returns:
        bool: True for the operator, or an owner or admin of the self-hosted organization.
    """
    if is_superadmin:
        return True
    organization = instance_organization(db)
    if organization is None:
        return False
    return (
        db.query(WorkspaceMember.user_id)
        .filter(
            WorkspaceMember.workspace_id == organization.id,
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.role.in_(ADMIN_ROLES),
        )
        .first()
        is not None
    )


def notify_admin_change(
    db: Session, workspace_id: str, changed: User, actor_id: str, old_role: str, new_role: str
) -> None:
    """Emails a workspace's other owners and admins when someone gains or loses admin rights.

    A stolen administrator account could quietly name accomplices; telling every other
    administrator makes an unexpected promotion visible at once.

    Args:
        db (Session): Database session.
        workspace_id (str): The workspace.
        changed (User): Account whose role changed.
        actor_id (str): Who changed it.
        old_role (str): Previous role.
        new_role (str): New role.
    """
    if (old_role in ADMIN_ROLES) == (new_role in ADMIN_ROLES):
        return
    workspace = db.get(Workspace, workspace_id)
    actor = db.get(User, actor_id)
    who = actor.email if actor is not None else "An administrator"
    where = workspace.name if workspace is not None else "your workspace"
    detail = (
        f"{who} made {changed.email} {new_role} of {where}."
        if new_role in ADMIN_ROLES
        else f"{who} removed {changed.email}'s administration rights in {where} (now {new_role})."
    )
    recipients = (
        db.query(User.email)
        .join(WorkspaceMember, WorkspaceMember.user_id == User.id)
        .filter(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.role.in_(ADMIN_ROLES),
            User.is_active.is_(True),
            User.id.notin_([changed.id, actor_id]),
        )
        .all()
    )
    for (email,) in recipients:
        sent = send_email(
            to_email=email,
            subject=f"Administrator change in {where}",
            text_body=(
                f"{detail}\n\nIf you did not expect this change, review the audit log in "
                "Settings > Audit Logs."
            ),
        )
        if not sent:
            logger.warning("[Admin Rights] Could not email %s about an admin change.", email)


def managed_account_ids(db: Session, is_superadmin: bool) -> set[str] | None:
    """Lists the accounts an instance administrator may see and act on.

    Args:
        db (Session): Database session.
        is_superadmin (bool): Whether the administrator is the platform operator.

    Returns:
        set[str] | None: None for the operator, who manages every account; otherwise the
            members of the company's organization, so a company administrator never sees
            people who were not invited into it.
    """
    if is_superadmin:
        return None
    organization = instance_organization(db)
    if organization is None:
        return set()
    return {
        uid
        for (uid,) in db.query(WorkspaceMember.user_id).filter(
            WorkspaceMember.workspace_id == organization.id
        )
    }
