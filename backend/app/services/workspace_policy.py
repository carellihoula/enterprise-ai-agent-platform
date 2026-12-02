"""Workspace-type rules shared by membership, invitation, and group endpoints.

Personal workspaces belong to a single user: they cannot invite collaborators and have no
user groups. Teams that need collaboration create a team workspace instead.
"""

from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.models.auth import Workspace

PERSONAL_PLAN_TIER = "personal"


def is_personal_workspace(db: Session, workspace_id: str) -> bool:
    """Tells whether a workspace is a single-user personal workspace.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID.

    Returns:
        bool: True for ``personal`` plan workspaces; False otherwise or when not found.
    """
    tier = db.query(Workspace.plan_tier).filter(Workspace.id == workspace_id).scalar()
    return (tier or "").strip().lower() == PERSONAL_PLAN_TIER


def ensure_collaborative_workspace(db: Session, workspace_id: str, feature: str) -> None:
    """Rejects collaboration features on personal workspaces.

    Args:
        db (Session): Database session.
        workspace_id (str): Workspace UUID targeted by the request.
        feature (str): Human-readable feature name used in the error message.

    Raises:
        DomainError: If the workspace is a personal workspace.
    """
    if is_personal_workspace(db, workspace_id):
        raise DomainError(
            f"{feature} are not available in a personal workspace. "
            "Create a team workspace to collaborate.",
            error_code="PERSONAL_WORKSPACE",
            status_code=400,
        )
