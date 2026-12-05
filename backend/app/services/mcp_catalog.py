"""Catalog of approved local (stdio) MCP servers and the policy deciding which may run.

On the SaaS platform, workspaces cannot type their own stdio command: that would let anyone run
arbitrary code on shared infrastructure. They pick a server from this catalog instead. Every
catalog package is installed at an exact version in the sandbox image
(``infra/mcp-sandbox/Dockerfile``), so a server starts from that frozen image without
downloading anything; servers that do not need the Internet run with no network at all. The
command always comes from the catalog, never from the request or the database row.

``MCP_STDIO_MODE`` selects the policy:

- ``disabled``: no stdio servers, remote Streamable HTTP and SSE servers only;
- ``catalog`` (default): catalog servers only;
- ``unrestricted``: free commands, still sandboxed, limited to workspace admins. Reserved for
  future self-hosted and desktop installs, where the code runs on the customer's machines.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.core.config import get_settings
from app.models.mcp import McpServerPayload

StdioMode = Literal["disabled", "catalog", "unrestricted"]
CATALOG_ID_KEY = "catalog_id"
_ADMIN_ROLES = frozenset({"owner", "admin"})


class StdioPolicyError(Exception):
    """Raised when a stdio server is not allowed by the platform policy.

    Attributes:
        status_code (int): HTTP status to return (403 forbidden or 422 invalid).
    """

    def __init__(self, message: str, status_code: int = 422) -> None:
        """Stores the message and HTTP status.

        Args:
            message (str): Explanation shown to the user.
            status_code (int): HTTP status to return.
        """
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CatalogEnvVar:
    """An environment variable a catalog server accepts.

    Attributes:
        name (str): Variable name.
        label (str): Human-readable label.
        required (bool): Whether the server needs it to start.
    """

    name: str
    label: str
    required: bool = True


@dataclass(frozen=True)
class CatalogServer:
    """An approved stdio MCP server, installed at a pinned version in the sandbox image.

    Attributes:
        id (str): Stable identifier stored on the server row (``extra.catalog_id``).
        name (str): Display name.
        description (str): What the server lets an agent do.
        package (str): Installed package and exact version, for review and display.
        command (str): Executable installed in the sandbox image.
        args (tuple[str, ...]): Fixed arguments.
        needs_network (bool): Whether the server calls the Internet; False runs it offline.
        env (tuple[CatalogEnvVar, ...]): Environment variables the server may receive.
        homepage (str): Source of the package.
        seccomp_profile (str | None): File name in ``app/engine/seccomp`` replacing Docker's
            default system call filter, or None to keep the default.
    """

    id: str
    name: str
    description: str
    package: str
    command: str
    args: tuple[str, ...] = ()
    needs_network: bool = False
    env: tuple[CatalogEnvVar, ...] = field(default_factory=tuple)
    homepage: str = ""
    seccomp_profile: str | None = None


# [Pinned Versions] Keep in sync with infra/mcp-sandbox/Dockerfile, which installs these exact
# versions; a version is only added once it has been published for at least two weeks
CATALOG: tuple[CatalogServer, ...] = (
    CatalogServer(
        id="fetch",
        name="Fetch",
        description="Reads web pages and returns them as Markdown for the agent.",
        package="mcp-server-fetch==2026.11.18",
        command="mcp-server-fetch",
        needs_network=True,
        homepage="https://pypi.org/project/mcp-server-fetch/",
    ),
    CatalogServer(
        id="time",
        name="Time",
        description="Gives the current time and converts between time zones.",
        package="mcp-server-time==2026.11.18",
        command="mcp-server-time",
        homepage="https://pypi.org/project/mcp-server-time/",
    ),
    CatalogServer(
        id="sequential-thinking",
        name="Sequential Thinking",
        description="Lets the agent break a hard problem into explicit, revisable steps.",
        package="@modelcontextprotocol/server-sequential-thinking@2.2.0",
        command="mcp-server-sequential-thinking",
        homepage="https://www.npmjs.com/package/@modelcontextprotocol/server-sequential-thinking",
    ),
    CatalogServer(
        id="playwright",
        name="Playwright Browser",
        description="Drives a headless Chromium browser: open pages, click, fill forms, read.",
        package="@playwright/mcp@0.0.86",
        command="playwright-mcp",
        args=("--headless", "--isolated", "--executable-path", "/usr/bin/chromium"),
        needs_network=True,
        homepage="https://www.npmjs.com/package/@playwright/mcp",
        # [Defense in Depth] The browser loads untrusted pages, so Chromium keeps its own
        # sandbox inside the container; it needs user namespaces, which only this profile allows
        seccomp_profile="chromium.json",
    ),
    CatalogServer(
        id="everything",
        name="Everything (test server)",
        description="Official MCP test server exposing sample tools, to check that MCP works.",
        package="@modelcontextprotocol/server-everything@2.3.1",
        command="mcp-server-everything",
        homepage="https://www.npmjs.com/package/@modelcontextprotocol/server-everything",
    ),
)
_CATALOG_BY_ID = {entry.id: entry for entry in CATALOG}


def current_stdio_mode() -> StdioMode:
    """Returns the stdio policy configured for this deployment.

    Returns:
        StdioMode: ``disabled``, ``catalog`` or ``unrestricted``.
    """
    return get_settings().mcp_stdio_mode


def get_catalog_server(catalog_id: object) -> CatalogServer | None:
    """Finds a catalog entry by id.

    Args:
        catalog_id (object): Value read from ``extra.catalog_id``.

    Returns:
        CatalogServer | None: The entry, or None when unknown.
    """
    return _CATALOG_BY_ID.get(catalog_id) if isinstance(catalog_id, str) else None


def catalog_entry_of(payload: McpServerPayload) -> CatalogServer | None:
    """Returns the catalog entry a stdio configuration refers to.

    Args:
        payload (McpServerPayload): Server configuration.

    Returns:
        CatalogServer | None: The entry, or None for remote or custom servers.
    """
    return get_catalog_server(payload.extra.get(CATALOG_ID_KEY))


def _from_catalog(payload: McpServerPayload, entry: CatalogServer) -> McpServerPayload:
    """Rebuilds a stdio configuration from its catalog entry.

    Args:
        payload (McpServerPayload): Incoming or stored configuration.
        entry (CatalogServer): Approved server.

    Returns:
        McpServerPayload: Same server with the catalog command and only declared variables.
    """
    allowed = {var.name for var in entry.env}
    return payload.model_copy(
        update={
            "command": entry.command,
            "args": list(entry.args),
            "env": {key: value for key, value in payload.env.items() if key in allowed},
            "extra": {**payload.extra, CATALOG_ID_KEY: entry.id},
        }
    )


def apply_stdio_policy(
    payload: McpServerPayload, role: str, mode: StdioMode | None = None
) -> McpServerPayload:
    """Checks a server configuration sent to the API against the stdio policy.

    Args:
        payload (McpServerPayload): Incoming configuration.
        role (str): Caller's workspace role.
        mode (StdioMode | None): Policy to apply; the configured one when omitted.

    Returns:
        McpServerPayload: The configuration to save or test (catalog servers get their pinned
        command whatever the request contained).

    Raises:
        StdioPolicyError: If the stdio server is not allowed.
    """
    if payload.type != "stdio":
        return payload
    effective = mode or current_stdio_mode()
    if effective == "disabled":
        raise StdioPolicyError(
            f"'{payload.name}': local (stdio) MCP servers are disabled on this platform. "
            "Use a remote server (Streamable HTTP or SSE)."
        )
    entry = catalog_entry_of(payload)
    if entry is not None:
        return _from_catalog(payload, entry)
    if effective == "catalog":
        raise StdioPolicyError(
            f"'{payload.name}': custom commands are not allowed on this platform. "
            "Pick a local server from the catalog, or use a remote HTTP or SSE server."
        )
    if role not in _ADMIN_ROLES:
        raise StdioPolicyError(
            "Only workspace owners and admins can add custom local (stdio) MCP servers.",
            status_code=403,
        )
    return payload


def runtime_stdio_payload(
    payload: McpServerPayload, mode: StdioMode | None = None
) -> McpServerPayload | None:
    """Decides, right before a stored server runs, what may actually be executed.

    A row saved under a looser policy, or edited outside the API, can never start a command
    the current policy forbids: catalog servers always run the catalog's pinned command.

    Args:
        payload (McpServerPayload): Stored configuration.
        mode (StdioMode | None): Policy to apply; the configured one when omitted.

    Returns:
        McpServerPayload | None: The configuration to run, or None when it must not run.
    """
    if payload.type != "stdio":
        return payload
    effective = mode or current_stdio_mode()
    if effective == "disabled":
        return None
    entry = catalog_entry_of(payload)
    if entry is not None:
        return _from_catalog(payload, entry)
    return payload if effective == "unrestricted" else None
