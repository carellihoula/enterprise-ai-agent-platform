# Enterprise AI Agent Platform

**Build, govern and run AI agents for your company, by configuration, on your own servers.**

Companies usually need a developer or an IT services firm to build AI agents. This platform ships the
engineering already done: a reliable agent runtime, connectors, a knowledge base (RAG), governance
and cost tracking. Your teams configure agents in a web interface; your IT team installs the
platform on its own infrastructure, with its own models, keys and data.

[Documentation](docs/README.md) ·
[Self-hosted install](docs/self-hosted.md) ·
[Hosted version](docs/saas.md) ·
[Agent runtime](docs/harness.md) ·
[License](#license)

---

## Why this platform

| | |
|---|---|
| **Your infrastructure, your data** | Install it with Docker Compose on your own server. Documents, conversations, traces and provider keys stay in your database. Use local models through Ollama or any OpenAI-compatible server. |
| **Agents as business components** | An agent is not just a chat window: it has tools, knowledge, sub-agents, skills, run budgets and policies, and will be callable from your own systems. |
| **A runtime you can trust** | Every run has step, token and time budgets. Tool calls are validated, deduplicated and isolated; failing tools are switched off; sensitive actions wait for human approval; outside content cannot make an agent send data out unnoticed. |
| **Governance built in** | Workspaces, five roles, groups, enterprise sign-in (OIDC), audit log, encrypted secrets. |
| **Costs and quality you can see** | A trace of every model call (latency, tokens, cost), spending per agent and workspace, and evaluations to check an agent still answers correctly after a change. |
| **Bring your own key** | Works with OpenAI, Anthropic, Google Gemini, Mistral, Groq, OpenRouter, Ollama and OpenAI-compatible endpoints (vLLM, LM Studio). You pay your provider directly. |

## Features

- **Agents**: instructions, model and provider, temperature and reasoning, tools, knowledge bases,
  skills, sub-agents, run limits and governance policies, shared privately, with groups or with the
  whole workspace.
- **Agent runtime (harness)**: live streaming of reasoning, tool calls and answers; durable runs
  that survive a page reload; a visible task list for multi-step work; parallel read-only tools;
  large tool outputs kept out of the context; answer review on complex runs.
  [How it works](docs/harness.md).
- **Knowledge (RAG)**: PDF (including scanned pages and charts, described by a vision model),
  Markdown, ODT, CSV and Excel. Spreadsheets become real SQL tables the agent queries read-only, so
  figures are computed, not guessed. Vectors are stored with pgvector.
- **Tools**: built-in tools (web search, web page reading, calculator, spreadsheet analysis, PDF
  extraction, JSON query, date and time) and any **MCP** server (remote, or local in a sandbox).
- **Sub-agents and skills**: delegate self-contained tasks to specialised agents; package reusable
  know-how as skills loaded on demand.
- **Memory**: per-session working memory and long-term memory across conversations.
- **Administration**: workspaces, roles and groups, invitations, audit log,
  and an instance page for single sign-on, the email server, system health and accounts.
- **Observability**: traces, usage and cost dashboards, editable model prices and, on a
  self-hosted install, export of every trace to Langfuse, Arize Phoenix or any OpenTelemetry tool.
- **Workflows**: link agents on a visual canvas, with parallel branches that merge again, run
  them on any text and follow each step. Conditions, schedules and triggers come later.

## Two ways to use it

**Self-hosted (main edition).** Install it on a company server; data and keys stay inside:

```bash
curl -fsSL https://github.com/carellihoula/enterprise-ai-agent-platform/releases/latest/download/get.sh | bash
```

It asks for the address, the HTTPS mode and the database (included, or your own PostgreSQL),
then starts everything. Open the address shown and create the administrator account. See the
[self-hosted guide](docs/self-hosted.md) for requirements, configuration, upgrades and backups.

**Hosted version.** A hosted instance for individuals and small teams, mainly to discover the
product without installing anything. You bring your own model key. See [Hosted version](docs/saas.md).

## Quick start for developers

Requirements: Docker. For hot reload, also Python 3.11+, [uv](https://docs.astral.sh/uv/) and
Node.js 20+.

Everything in Docker (app on http://localhost:3000, test emails on http://localhost:8025):

```bash
cp .env.example .env
docker compose up -d --build
```

With hot reload, run the services in Docker and the code on your machine. In `.env`, point
`DATABASE_URL` to `postgresql+psycopg://ai_user:ai_password@localhost:5432/ai_platform_db`, then:

```bash
docker compose up -d postgres redis mailpit minio
uv sync --all-packages
cd backend && uv run python -m app.core.db_setup && uv run uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

Checks run in CI:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy backend/app tests/
uv run pytest
cd frontend && npx tsc --noEmit
```

See [Development](docs/development.md) for the architecture, coding rules and tests.

## Documentation

All guides are in [`docs/`](docs/README.md):

- Getting started: [concepts and first agent](docs/getting-started.md)
- Running it: [self-hosted](docs/self-hosted.md), [hosted version](docs/saas.md), [configuration reference](docs/configuration.md)
- Building agents: [agents](docs/agents.md), [models and providers](docs/models.md), [knowledge (RAG)](docs/knowledge.md), [tools and MCP](docs/tools-and-mcp.md), [sub-agents and skills](docs/subagents-and-skills.md), [evaluations](docs/evaluations.md), [workflows](docs/workflows.md)
- Trust: [agent runtime](docs/harness.md), [security](docs/security.md)
- Operating it: [administration](docs/administration.md), [observability](docs/observability.md), [API](docs/api.md)
- Contributing: [development](docs/development.md)

## License

Copyright (C) 2026 The Enterprise AI Agent Platform authors.

This program is free software: you can redistribute it and/or modify it under the terms of the
**GNU Affero General Public License version 3** as published by the Free Software Foundation. See
[LICENSE](LICENSE).

In short: you can use, study, modify and self-host it freely, including inside your company. If you
modify it and let people use it over a network, you must offer them the source code of your
modified version under the same license.
