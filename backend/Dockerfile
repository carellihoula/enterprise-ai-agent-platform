FROM ghcr.io/astral-sh/uv:latest AS uv
FROM python:3.11-slim

WORKDIR /app

# Copy uv binary from official image for ultra-fast installs
COPY --from=uv /uv /uvx /bin/

# [Dependencies] Copy project metadata, lockfile, and README.md
COPY pyproject.toml uv.lock README.md ./

# [Install] Sync dependencies using uv
RUN uv sync --frozen --no-dev

# [Source Code] Copy packages, backend source code and the migration configuration
COPY packages /app/packages
COPY backend /app/backend
COPY alembic.ini /app/alembic.ini

# [Environment] Activate uv virtualenv & set PYTHONPATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH=/app/backend:/app/packages/engine

# [Version] Set by the release workflow from the Git tag; shown in Settings > Instance
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION

EXPOSE 8000

WORKDIR /app/backend

# [Self-Hosted] Installs or upgrades the database before starting the API
ENTRYPOINT ["/app/backend/docker-entrypoint.sh"]
