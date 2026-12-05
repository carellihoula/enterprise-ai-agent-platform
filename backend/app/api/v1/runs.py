"""API endpoints to follow, resume and stop durable agent runs.

A run belongs to the user who started it: other members of the workspace cannot read its
events or stop it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.auth import AuthContext, require_permission
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.services.agent_runs import active_run_id, get_owned_run, request_cancel, stream_run

router = APIRouter(prefix="/chat/runs", tags=["Chat"])


class ActiveRunResponse(BaseModel):
    """The run still executing in a conversation, if any.

    Attributes:
        run_id (str | None): Run UUID, or None when nothing is executing.
    """

    run_id: str | None = None


def _require_run(run_id: str, ctx: AuthContext) -> None:
    """Rejects a run the caller does not own.

    Args:
        run_id (str): Run UUID.
        ctx (AuthContext): Caller.

    Raises:
        DomainError: 404 when the run is missing or belongs to someone else.
    """
    if get_owned_run(run_id, ctx.workspace_id, ctx.user_id) is None:
        raise DomainError(f"Run '{run_id}' not found.", error_code="RUN_NOT_FOUND", status_code=404)


@router.get("/active", response_model=ActiveRunResponse, status_code=status.HTTP_200_OK)
def get_active_run(
    session_id: Annotated[str, Query(description="Conversation UUID")],
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))],
) -> ActiveRunResponse:
    """Returns the run still executing in a conversation, to reattach after a reload.

    Args:
        session_id (str): Conversation UUID.
        ctx (AuthContext): Caller.

    Returns:
        ActiveRunResponse: The running run, or none.
    """
    return ActiveRunResponse(run_id=active_run_id(session_id, ctx.workspace_id, ctx.user_id))


@router.get("/{run_id}/stream", status_code=status.HTTP_200_OK)
async def resume_run_stream(
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))],
    after: Annotated[int, Query(ge=0, description="Last event number already received")] = 0,
) -> StreamingResponse:
    """Streams a run's events after a position: replays what was missed, then follows live.

    Args:
        run_id (str): Run UUID.
        ctx (AuthContext): Caller.
        after (int): Last event number the client has.

    Returns:
        StreamingResponse: Server-Sent Events, in the same format as the chat stream.
    """
    _require_run(run_id, ctx)
    return StreamingResponse(
        stream_run(run_id, after=after),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{run_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_run(
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))],
) -> dict[str, str]:
    """Stops a run; what it produced so far is kept in the conversation.

    Args:
        run_id (str): Run UUID.
        ctx (AuthContext): Caller.

    Returns:
        dict[str, str]: The run id.
    """
    _require_run(run_id, ctx)
    request_cancel(run_id)
    return {"run_id": run_id}
