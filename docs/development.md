# Development

## Setup

Requirements: Docker; for hot reload also Python 3.11+, [uv](https://docs.astral.sh/uv/) and
Node.js 20+.

Everything in Docker:

```bash
cp .env.example .env
docker compose up -d --build
```

| Service | Address |
|---|---|
| App | http://localhost:3000 |
| API and its reference | http://localhost:8000, http://localhost:8000/docs |
| Test emails (Mailpit) | http://localhost:8025 |
| Object storage (MinIO) | console on the port published in `docker-compose.yml` |

With hot reload, run the services in Docker and the code locally. In `.env`, set
`DATABASE_URL=postgresql+psycopg://ai_user:ai_password@localhost:5432/ai_platform_db`, then:

```bash
docker compose up -d postgres redis mailpit minio
uv sync --all-packages
cd backend && uv run python -m app.core.db_setup && uv run uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

`app.core.db_setup` prepares the database: it installs the schema on an empty database and applies
pending migrations otherwise. The backend Docker image runs it on every start.

## Repository layout

| Path | Content |
|---|---|
| `backend/` | FastAPI application ([architecture](ARCHITECTURE.md)). |
| `backend/alembic/` | Database migrations. |
| `frontend/` | Next.js application. |
| `packages/` | Agent engine spec compiler and Python SDK (workspace packages). |
| `tests/unit`, `tests/integration` | Pytest suites. |
| `tests/evals` | Harness evaluations against real models. |
| `deploy/self-hosted/` | Production install for one server. |
| `infra/` | Sandbox image for MCP servers, and deployment experiments. |
| `docs/` | This documentation. |

## Coding rules

The full rules are in [`AGENTS.md`](../AGENTS.md). The essentials:

- **English only**: code, comments, UI text, API messages, emails and docs.
- **Google-style docstrings** on every module, class and function (summary, Args, Returns, Raises).
- **Comments explain why**, in the form `# [Context] Explanation`.
- **Frontend**: shadcn/ui and Tailwind, `lucide-react` icons, no emojis; components under about
  250 lines, split by feature; server data only through React Query with keys from
  `lib/queryKeys.ts` (workspace data under `["ws", workspaceId]`).
- **Toasts** only for important events and errors.
- **Database changes**: edit the models in `backend/app/models/`, then generate the migration,
  never write it by hand:

  ```bash
  uv run alembic revision --autogenerate -m "describe the change"
  uv run alembic upgrade head
  ```

- **Documentation**: the `docs/` Markdown files are the documentation site. A page listed in
  `docs/README.md` is published at `/docs/<file name>` and on `docs.localhost:3000` in development.
- **Tests** for critical logic only: security and permissions, multi-provider behavior, essential
  endpoints, the harness.

## Checks

The CI runs:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy backend/app tests/
uv run pytest
```

plus Docker builds of both images. Before a frontend change:

```bash
cd frontend && npx tsc --noEmit && npx eslint src
```

Pre-commit hooks run ruff, formatting and mypy on commit.

## Harness evaluations

See [agent runtime > evaluations](harness.md#evaluations). Run them with a real model before
merging changes to the tool loop, the policies or the prompts.

## Releases

Pushing a tag `vX.Y.Z` builds and publishes the backend and frontend images to GitHub Container
Registry (`.github/workflows/release.yml`), tagged with the version and `latest`. Self-hosted
installs pull them.

## License of contributions

The project is licensed under the [GNU AGPL-3.0](../LICENSE). By contributing you agree that your
contribution is licensed under the same terms.
