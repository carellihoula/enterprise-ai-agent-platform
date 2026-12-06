# Architecture

## Components

```
Browser ──► Caddy (HTTPS) ──► frontend (Next.js)
                 │
                 └── /api/* ──► backend (FastAPI)
                                   │  agent runtime, API, auth
                                   ├──► PostgreSQL + pgvector   all data, vectors, spreadsheet tables
                                   ├──► Redis                    cache, rate limits, live runs
                                   ├──► file storage             local volume or S3-compatible
                                   ├──► model providers          OpenAI, Anthropic, Gemini, Ollama...
                                   ├──► MCP servers              remote (HTTP/SSE) or sandboxed stdio
                                   └──► OTLP collector           optional trace export
```

In development, the frontend calls the backend directly on port 8000; in production a single
origin serves both, so cookies and streaming work without CORS.

## Backend (`backend/app/`)

| Folder | Content |
|---|---|
| `api/v1/` | HTTP endpoints: auth, setup, workspaces, agents, chat and runs, sessions, knowledge, MCP, tools, skills, memories, models, observability, instance administration. |
| `engine/` | The agent runtime: tool loop (`langchain_tools.py`), policies and approvals (`policies.py`), built-in tools, MCP client and sessions, sub-agent runner, task list, tool output offloading, short and long-term memory. |
| `services/` | Business logic: durable runs (`agent_runs.py`), knowledge ingestion and search (`knowledge/`), skills, sub-agents, storage, email, instance settings and status, observability. |
| `providers/llm/` | One adapter over LangChain for every model provider, with reasoning extraction and usage instrumentation. |
| `models/` | SQLAlchemy models, the single source of truth for the schema (Alembic migrations are generated from them). |
| `core/` | Configuration, database, authentication and permissions, encryption, cache, rate limits, audit, telemetry, database preparation on start. |

## Frontend (`frontend/src/`)

Next.js and React, with shadcn/ui components and Tailwind CSS. Server data goes through TanStack
React Query with centralised keys (`lib/queryKeys.ts`); components are small and grouped by feature
under `components/<feature>/`.

## How a message becomes an answer

1. The browser posts the message to `/api/v1/chat/stream`.
2. The backend resolves the agent, its provider key (decrypted), tools, knowledge, skills and
   sub-agents, and starts a **durable run** owned by the server.
3. The tool loop streams the model's reasoning, tool calls and tokens. Each event is stored and
   pushed to the browser as Server-Sent Events.
4. Tool calls go through validation, policies and approvals, then run (in parallel when read-only).
5. The final answer and the trace (model calls, tools, tokens, costs) are stored. A reload resumes
   the stream from the last stored event.

See [agent runtime](harness.md) for the details of step 3 and 4.

## Data isolation

Every table that holds customer data carries a `workspace_id`, and every query filters on it.
Knowledge search adds a second check on the results; spreadsheet tables live in one PostgreSQL
schema per workspace, read through a role that can only read that schema.

## Deployment

- `docker-compose.yml` (repository root): development stack, with Mailpit, MinIO and Adminer.
- `deploy/self-hosted/`: production stack for one server, with Caddy, using published images.
- `infra/mcp-sandbox/`: the image local MCP servers run in.
- `.github/workflows/`: CI (lint, types, tests, Docker builds), harness evaluations, image release.
