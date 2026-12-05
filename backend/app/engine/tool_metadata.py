"""Metadata flags the tool loop reads on tools.

Kept in a module without dependencies so any tool builder (built-in, MCP, knowledge, skills)
can mark its tools without importing the tool loop.
"""

from typing import Any

READ_ONLY_KEY = "read_only"
# [Parallelism] Read-only tools change nothing, so the calls of one round can run together
READ_ONLY: dict[str, Any] = {READ_ONLY_KEY: True}


def is_read_only(tool: Any) -> bool:
    """Tells whether a tool only reads data.

    Args:
        tool (Any): LangChain tool.

    Returns:
        bool: True when the tool was marked read-only by its builder.
    """
    return bool((getattr(tool, "metadata", None) or {}).get(READ_ONLY_KEY))
