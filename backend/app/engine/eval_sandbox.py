"""Evaluation sandbox: keeps tools that change data from running while an agent is evaluated.

An evaluation sends dozens of questions to an agent; tools that send emails, write files or
change records would act for real each time. Inside the sandbox only read-only tools run,
plus delegation, whose sub-agents inherit the sandbox. The flag lives in a context variable,
so tasks started from the evaluation (parallel delegations) see it too.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from app.engine.tool_metadata import is_read_only

# [Modes] None outside evaluations; True blocks tools that change data, False lets them run
_BLOCKING: ContextVar[bool | None] = ContextVar("eval_sandbox_blocking", default=None)

# [Delegation] Delegating changes nothing by itself; the sub-agent's own tools are checked
_ALWAYS_ALLOWED = frozenset({"delegate_task"})

BLOCKED_REASON = (
    "Blocked during evaluation: this tool can change data, and evaluations only run "
    "read-only tools."
)


@contextmanager
def eval_sandbox(block_side_effects: bool = True) -> Iterator[None]:
    """Marks the enclosed code, and the tasks it starts, as an evaluation.

    Args:
        block_side_effects (bool, optional): Whether tools that may change data are blocked.
            Defaults to True.

    Yields:
        None: Control to the enclosed block.
    """
    token = _BLOCKING.set(block_side_effects)
    try:
        yield
    finally:
        _BLOCKING.reset(token)


def is_active() -> bool:
    """Tells whether the current code runs inside an evaluation.

    Returns:
        bool: True inside ``eval_sandbox``, whether or not it blocks tools.
    """
    return _BLOCKING.get() is not None


def blocks(tool_name: str, tool: Any) -> bool:
    """Tells whether the sandbox stops a tool call.

    Args:
        tool_name (str): Requested tool name.
        tool (Any): The tool, whose read-only flag is checked.

    Returns:
        bool: True when a blocking evaluation is running and the tool may change data.
    """
    if not _BLOCKING.get() or tool_name in _ALWAYS_ALLOWED:
        return False
    return not is_read_only(tool)
