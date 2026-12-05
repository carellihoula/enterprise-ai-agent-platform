"""Metadata flags the tool loop and the policy read on tools.

Kept in a module without dependencies so any tool builder (built-in, MCP, knowledge, skills)
can mark its tools without importing the tool loop. The flags follow the MCP tool annotations:

- ``read_only``: the tool changes nothing (calls of one round can run in parallel);
- ``destructive``: the tool may delete or overwrite data (a high-impact action);
- ``open_world``: the tool reaches outside systems (the web, third-party services); what it
  returns is untrusted, and what it sends may leave the platform.

``hinted`` tells that the flags were declared, so the policy trusts them over tool names.
"""

from typing import Any

READ_ONLY_KEY = "read_only"
DESTRUCTIVE_KEY = "destructive"
OPEN_WORLD_KEY = "open_world"
HINTED_KEY = "hinted"
# [Parallelism] Read-only tools change nothing, so the calls of one round can run together
READ_ONLY: dict[str, Any] = {READ_ONLY_KEY: True, HINTED_KEY: True}
# [Untrusted Sources] Read-only tools that bring outside content (web pages, search results)
OPEN_WORLD_READ: dict[str, Any] = {READ_ONLY_KEY: True, OPEN_WORLD_KEY: True, HINTED_KEY: True}


def _flag(tool: Any, key: str) -> bool:
    """Reads one boolean flag of a tool.

    Args:
        tool (Any): LangChain tool.
        key (str): Flag name.

    Returns:
        bool: The flag value, False when absent.
    """
    return bool((getattr(tool, "metadata", None) or {}).get(key))


def is_read_only(tool: Any) -> bool:
    """Tells whether a tool only reads data.

    Args:
        tool (Any): LangChain tool.

    Returns:
        bool: True when the tool was marked read-only by its builder.
    """
    return _flag(tool, READ_ONLY_KEY)


def is_destructive(tool: Any) -> bool:
    """Tells whether a tool may delete or overwrite data.

    Args:
        tool (Any): LangChain tool.

    Returns:
        bool: True when declared destructive.
    """
    return _flag(tool, DESTRUCTIVE_KEY)


def is_open_world(tool: Any) -> bool:
    """Tells whether a tool reaches outside systems.

    Args:
        tool (Any): LangChain tool.

    Returns:
        bool: True when declared open-world.
    """
    return _flag(tool, OPEN_WORLD_KEY)


def has_hints(tool: Any) -> bool:
    """Tells whether a tool's behavior flags were declared by its builder or server.

    Args:
        tool (Any): LangChain tool.

    Returns:
        bool: True when the flags can be trusted over the tool name.
    """
    return _flag(tool, HINTED_KEY)


def mcp_tool_metadata(schema: dict[str, Any]) -> dict[str, Any]:
    """Turns MCP tool annotations into tool flags, with the MCP specification defaults.

    Without annotations a tool is assumed to write, possibly destructively, to the outside
    world: the safe defaults of the specification.

    Args:
        schema (dict[str, Any]): Discovered tool schema with its annotation hints.

    Returns:
        dict[str, Any]: Tool metadata flags.
    """
    read_only = bool(schema.get("readOnly"))
    destructive = schema.get("destructive")
    open_world = schema.get("openWorld")
    return {
        READ_ONLY_KEY: read_only,
        DESTRUCTIVE_KEY: (not read_only) if destructive is None else bool(destructive),
        OPEN_WORLD_KEY: True if open_world is None else bool(open_world),
        HINTED_KEY: True,
    }
