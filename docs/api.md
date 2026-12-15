# API

Agents can be called from your own systems: a CRM, a ticketing tool, a script, a scheduled job.
The backend serves an interactive reference of every endpoint at `/docs` (Swagger UI) and
`/redoc`. In development it is at http://localhost:8000/docs. On a self-hosted install the proxy
only forwards `/api/*`, so these pages are not public. Export the reference from the server with:

```bash
docker compose exec -T backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/openapi.json').read().decode())" \
  > openapi.json
```

## Authentication

API keys are not offered in the interface yet (they will come back with access levels). Until
then, an existing key is sent as a bearer token:

```
Authorization: Bearer sk-plat-...
```

The key belongs to one workspace and acts with its creator's permissions in that workspace
(narrowed further if the key was created with scopes). It is shown once; store it in your secret
manager.

## Ask an agent

`POST /api/v1/chat` returns the complete answer. Pass the agent's id and the model it is configured
with; the agent's instructions, tools, knowledge, skills, sub-agents, limits and policies apply.
The agent's live [version](agents.md#versions) answers, and its model, prompt and temperature
override the ones in the request. An agent that was never published is refused with `409`;
test drafts with [evaluations](evaluations.md).

```bash
curl -s https://ai.example.com/api/v1/chat \
  -H "Authorization: Bearer $PLATFORM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "AGENT_ID",
    "provider_name": "openai",
    "model_name": "gpt-4o-mini",
    "messages": [{"role": "user", "content": "Summarize ticket #4821 and propose a reply."}]
  }'
```

Response:

```json
{"content": "...", "provider_name": "openai", "model_name": "gpt-4o-mini", "usage": {"total_tokens": 1834}}
```

- Pass `session_id` to keep a conversation across calls (it is stored like a Playground session).
  A conversation keeps the agent it started with: another `agent_id` on the same session is
  refused with `409`.
- A private agent, or one not shared with the key's creator, answers `404`.
- Actions that need a **human approval** cannot pause in this synchronous call: they are refused
  and the agent says so. Use the streaming endpoint, or adjust the agent's policies for automated
  use.
- The endpoint is rate limited (30 requests per minute).

## Streaming

`POST /api/v1/chat/stream` takes the same body and returns Server-Sent Events: reasoning, tool
calls as they start and end, tokens, approval requests, then the end of the run. Runs are durable:

- `GET /api/v1/chat/runs/active?session_id=...` returns the run in progress for a session;
- `GET /api/v1/chat/runs/{run_id}/stream?after=N` resumes the event stream after event `N`;
- `POST /api/v1/chat/runs/{run_id}/cancel` stops the run;
- `POST /api/v1/chat/approvals/{approval_id}` with `{"decision": "approve"}` or
  `{"decision": "reject"}` answers a pending approval.

## Other endpoints

The same API manages agents, sessions, knowledge bases, MCP servers, skills, members and usage.
Agent versions live under `/api/v1/agents/{id}/versions` (list, publish, read, `activate`,
`restore`) and `/api/v1/agents/{id}/draft/discard`.
The OpenAPI reference (`/docs`) is the complete, always up-to-date list.
