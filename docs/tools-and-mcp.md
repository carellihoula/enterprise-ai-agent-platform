# Tools and MCP

Tools are what an agent can do besides writing text. Enable them per agent.

## Built-in tools

| Tool | What it does | Notes |
|---|---|---|
| `web_search` | Searches the web. | Needs `TAVILY_API_KEY`. Reads outside content. |
| `fetch_webpage` | Reads a web page as text. | Reads outside content. |
| `calculator` | Evaluates math expressions safely. | |
| `analyze_spreadsheet` | Analyses an attached CSV or Excel file. | |
| `parse_csv_excel` | Reads an attached CSV or Excel file. | |
| `extract_pdf_text` | Extracts the text of an attached PDF. | |
| `json_query` | Queries JSON data. | |
| `get_current_datetime` | Returns the current date and time. | |

Each built-in tool has a detail page in **Tools**: what it is for, example requests, requirements
and limits, its arguments, the description the model reads, and a **Try it** panel. File tools
only read files attached in the current workspace by the current user, never files of the server.
`fetch_webpage` checks every redirect against internal addresses and reads at most 3 MB of text.

The runtime also gives agents tools of its own when relevant: `search_knowledge` and
`query_tables` (knowledge bases), `delegate_task` (sub-agents), `load_skill` and
`read_skill_resource` (skills), `update_task_list` (multi-step plans), and a reader for large tool
outputs kept out of the context.

## MCP servers

The [Model Context Protocol](https://modelcontextprotocol.io) connects agents to other systems:
ticketing, CRM, document management, databases, internal APIs. Add servers in **MCP**, then choose
which agents use them.

| Transport | Where it runs |
|---|---|
| **Streamable HTTP**, **SSE** (remote) | On another server. The platform connects to its URL. |
| **stdio** (local) | Started by the platform, inside a sandbox container (see below). |

- **Secrets** (environment variables, `Authorization` headers) are stored encrypted, used only when
  the server is started or called, and returned masked by the API.
- **One connection per server and per run**: a server is connected on first use and reused for
  every call in the same answer.
- **Tool hints** declared by the server (read-only, destructive, open-world) are used by the
  [governance policies](security.md#governance-policies): read-only tools can run in parallel,
  destructive ones can require approval.

### Remote servers on private networks

To prevent server-side request forgery, remote MCP URLs that resolve to **private, loopback or
link-local addresses are refused**. A self-hosted install therefore cannot reach an MCP server on
the company's internal network by its private address yet. Expose it on a routable address, or
wait for the planned allowlist of internal networks.

## Sandbox

Local (stdio) servers never run in the backend process. Each one starts in a disposable Docker
container:

- no Linux capabilities, `no-new-privileges`, unprivileged user;
- limited to 1 CPU, 1 GB of memory and 256 processes;
- a seccomp profile when the server needs one;
- **no network at all** for servers that do not need it, or an isolated network otherwise;
- no access to the backend's secrets.

`MCP_STDIO_MODE` decides which local servers may run:

| Mode | Behavior | Default for |
|---|---|---|
| `disabled` | Remote servers only. | Self-hosted |
| `catalog` | Only approved servers, installed at a pinned version in the sandbox image. Workspaces pick from the catalog; the command never comes from the user. | Hosted version |
| `unrestricted` | Administrators may enter any command; it still runs in the sandbox. | — |

The sandbox needs the backend to start containers, hence access to the Docker socket. On a
self-hosted install this gives the backend container control of the Docker host: enable local
servers only if you accept that.
