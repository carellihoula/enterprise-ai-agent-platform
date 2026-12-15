# Documentation

Enterprise AI Agent Platform lets a company build, govern and run AI agents by configuration, on
its own infrastructure or on a hosted instance.

## Start here

- [Getting started](getting-started.md): concepts, and your first agent in ten minutes.

## Run the platform

- [Self-hosted](self-hosted.md): install on your server with Docker Compose, configure, upgrade,
  back up, use your own PostgreSQL.
- [Hosted version (SaaS)](saas.md): what the hosted instance is for, and how to bring your own key.
- [Configuration reference](configuration.md): every environment variable.

## Build agents

- [Agents](agents.md): instructions, model, tools, knowledge, limits, policies, sharing and versions.
- [Models and providers](models.md): cloud providers, local models, keys, reasoning.
- [Knowledge (RAG)](knowledge.md): documents, spreadsheets as SQL tables, embeddings, search.
- [Tools and MCP](tools-and-mcp.md): built-in tools, MCP servers, the sandbox.
- [Sub-agents and skills](subagents-and-skills.md): delegation and reusable know-how.
- [Evaluations](evaluations.md): golden datasets, LLM judge, trajectories and regressions
  before publishing.
- [Workflows](workflows.md): link agents on a canvas, in parallel or one after the other.

## Trust and operations

- [Agent runtime (harness)](harness.md): how a run works, budgets, error handling, review.
- [Security](security.md): governance policies, approvals, prompt injection, secrets, isolation.
- [Administration](administration.md): workspaces, roles, groups, invitations, audit,
  instance settings.
- [Observability](observability.md): traces, usage and costs, export to Langfuse, Phoenix or any
  OpenTelemetry tool.
- [API](api.md): call agents from your own systems.

## Contribute

- [Development](development.md): local setup, coding rules, tests and evaluations.
- [Architecture](ARCHITECTURE.md): components and how a request flows through them.
- [Enterprise adoption roadmap](enterprise-roadmap.md): what is done and what comes next, by
  priority.

## Status of features

| Area | Status |
|---|---|
| Agents, tools, MCP (remote), knowledge, sub-agents, skills, memory | Available |
| Self-hosted install with Docker Compose, SSO, instance administration, backups | Available |
| Local (stdio) MCP servers on self-hosted | Disabled by default (needs Docker socket access) |
| Agent evaluations (datasets, LLM judge, regressions) | Available |
| Trace export to Langfuse, Arize Phoenix or any OpenTelemetry tool | Available (self-hosted only) |
| Workflows: agents linked on a canvas, parallel branches, run on demand | Available (v1) |
| Workflow conditions, approval steps, schedules and triggers | Planned |
| Offline mode, Ollama profile with recommended models | Planned |
| Several backend replicas, Kubernetes (Helm) | Planned |
| Vector databases other than pgvector (Qdrant first) | Planned |
