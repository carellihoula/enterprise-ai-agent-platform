"""Task list tool: the agent plans multi-step work and ticks steps off as it goes.

Planning is a tool rather than a forced step: for a simple request the agent just answers; for
a complex one it writes a short list, keeps it current, and the user sees the progress.
"""

import json
from typing import Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.engine.tool_metadata import READ_ONLY

TASK_LIST_TOOL = "update_task_list"
_MAX_TASKS = 12

TASK_LIST_GUIDANCE = (
    f"Task list: only when a request needs at least 3 distinct steps (for example several tool "
    f"calls plus a synthesis), call `{TASK_LIST_TOOL}` first with a short plan, then again "
    "whenever a step starts or finishes (exactly one step in_progress, all done at the end). "
    "Never use it for a single answer, a single tool call or writing a text."
)


class _Task(BaseModel):
    """One step of the plan."""

    title: str = Field(..., min_length=1, max_length=120, description="Short step title")
    status: Literal["pending", "in_progress", "done"] = Field(
        default="pending", description="Step status"
    )


class _TaskListArgs(BaseModel):
    """Arguments of the task list tool."""

    tasks: list[_Task] = Field(
        ..., min_length=1, max_length=_MAX_TASKS, description="The whole plan, in order"
    )


async def _update_task_list(tasks: list[_Task | dict[str, str]]) -> str:
    """Acknowledges a new version of the plan.

    The list itself reaches the user through the tool call arguments shown in the trace.

    Args:
        tasks (list[_Task | dict[str, str]]): Whole plan, as models or plain dicts.

    Returns:
        str: Short progress summary for the model.
    """
    steps = [task if isinstance(task, _Task) else _Task.model_validate(task) for task in tasks]
    done = sum(1 for task in steps if task.status == "done")
    current = next((task.title for task in steps if task.status == "in_progress"), None)
    return json.dumps(
        {"ok": True, "progress": f"{done}/{len(steps)} done", "current_step": current}
    )


def build_task_list_tool() -> StructuredTool:
    """Builds the task list tool.

    Returns:
        StructuredTool: The ``update_task_list`` tool.
    """
    return StructuredTool(
        name=TASK_LIST_TOOL,
        description=(
            "Write or update your plan for a multi-step task: the whole list of steps with "
            "their status. Not needed for simple requests."
        ),
        args_schema=_TaskListArgs,
        coroutine=_update_task_list,
        # [Parallelism] Changes nothing outside the conversation
        metadata=dict(READ_ONLY),
    )
