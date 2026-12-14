"""API endpoints for inspecting and testing native builtin tools.

This module exposes FastAPI routes for listing registered builtin tools and
executing interactive test runs against them.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.core.auth import AuthContext, require_permission
from app.core.permissions import Permission
from app.engine.builtin_tools import execute_builtin_tool, list_builtin_tools
from app.services.observability import TelemetryContext, set_telemetry_context

router = APIRouter(prefix="/tools", tags=["Tools"])


class BuiltinToolDocResponse(BaseModel):
    """Human documentation of a builtin tool, shown on its catalog card and detail page.

    Attributes:
        summary (str): One line for the catalog card.
        overview (str): What the tool does.
        use_cases (list[str]): Situations where an agent should call it.
        example_prompts (list[str]): User requests that typically trigger it.
        limits (list[str]): Limits, timeouts and safety rules.
        requirements (list[str]): Configuration it needs before it works.
    """

    summary: str
    overview: str
    use_cases: list[str]
    example_prompts: list[str]
    limits: list[str]
    requirements: list[str]


class BuiltinToolSchemaResponse(BaseModel):
    """Public descriptor schema for a native builtin tool.

    Attributes:
        name (str): Unique tool identifier.
        description (str): Description the model reads to decide when to call the tool.
        category (str): Functional category label.
        parameters_schema (dict[str, Any]): JSON Schema of accepted arguments.
        sample_args (dict[str, Any]): Pre-filled example arguments for testing.
        doc (BuiltinToolDocResponse | None): Human documentation, when the tool has some.
    """

    name: str
    description: str
    category: str
    parameters_schema: dict[str, Any]
    sample_args: dict[str, Any]
    doc: BuiltinToolDocResponse | None = None


class BuiltinToolExecuteRequest(BaseModel):
    """Payload schema for executing a native builtin tool test run.

    Attributes:
        name (str): Target builtin tool identifier.
        arguments (dict[str, Any]): Input arguments dictionary.
    """

    name: str = Field(..., min_length=1, description="Builtin tool name")
    arguments: dict[str, Any] = Field(default_factory=dict, description="Tool input arguments")


class BuiltinToolExecuteResponse(BaseModel):
    """Response schema reporting the outcome of a builtin tool execution.

    Attributes:
        ok (bool): True if the tool succeeded without raising an error.
        result (dict[str, Any] | None): Structured JSON output returned by the tool.
        error (str | None): Error message if execution failed.
        latency_ms (int): Execution duration in milliseconds.
    """

    ok: bool
    result: dict[str, Any] | None = None
    error: str | None = None
    latency_ms: int = 0


@router.get(
    "/builtin",
    response_model=list[BuiltinToolSchemaResponse],
    status_code=status.HTTP_200_OK,
)
def get_builtin_tools(
    _ctx: Annotated[AuthContext, Depends(require_permission(Permission.TOOLS_READ.value))],
) -> list[BuiltinToolSchemaResponse]:
    """Lists all available native builtin tools and their JSON parameter schemas."""
    return [BuiltinToolSchemaResponse(**item) for item in list_builtin_tools()]


@router.post(
    "/builtin/test",
    response_model=BuiltinToolExecuteResponse,
    status_code=status.HTTP_200_OK,
)
async def run_builtin_tool_test(
    payload: BuiltinToolExecuteRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.TOOLS_EXECUTE.value))],
) -> BuiltinToolExecuteResponse:
    """Executes a native builtin tool with the provided arguments for live testing.

    The run is scoped to the caller's workspace and user, so file tools can only open the
    caller's own attachments.
    """
    set_telemetry_context(
        TelemetryContext(workspace_id=ctx.workspace_id, user_id=ctx.user_id, kind="tool_test")
    )
    outcome = await execute_builtin_tool(payload.name, payload.arguments)
    return BuiltinToolExecuteResponse(**outcome)
