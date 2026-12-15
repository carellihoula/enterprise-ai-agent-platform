"""FastAPI application entry point for the Enterprise AI Agent Platform API.

This module initializes the core FastAPI web application, registers route routers,
configures exception handlers, and defines baseline system health endpoints.
"""

import asyncio
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.agent_versions import router as agent_versions_router
from app.api.v1.agents import router as agents_router
from app.api.v1.attachments import router as attachments_router
from app.api.v1.audit_logs import router as audit_logs_router
from app.api.v1.auth import router as auth_router
from app.api.v1.chat import router as chat_router
from app.api.v1.eval_runs import router as eval_runs_router
from app.api.v1.evals import router as evals_router
from app.api.v1.instance_admin import router as instance_admin_router
from app.api.v1.instance_observability import router as instance_observability_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.mcp import router as mcp_router
from app.api.v1.memories import router as memories_router
from app.api.v1.model_catalog import router as model_catalog_router
from app.api.v1.models import router as models_router
from app.api.v1.observability import router as observability_router
from app.api.v1.observability_pricing import router as observability_pricing_router
from app.api.v1.runs import router as runs_router
from app.api.v1.scim import router as scim_router
from app.api.v1.scim import scim_error_response
from app.api.v1.sessions import router as sessions_router
from app.api.v1.setup import router as setup_router
from app.api.v1.skills import router as skills_router
from app.api.v1.tools import router as tools_router
from app.api.v1.workflows import router as workflows_router
from app.api.v1.workspace import router as workspace_router
from app.core.config import get_settings
from app.core.database import init_db
from app.core.errors import register_exception_handlers
from app.core.observability import setup_telemetry, shutdown_telemetry
from app.core.rate_limit import limiter
from app.services.evals.runner import bind_event_loop, fail_interrupted_runs
from app.services.instance_status import app_version
from app.services.knowledge.ingestion import (
    purge_vision_cache_periodically,
    resume_pending_ingestions,
)
from app.services.scim_users import ScimRequestError
from app.services.workflows import runner as workflow_runner

# [Initialization] Load global settings singleton
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    """Lifespan event handler managing application startup and shutdown operations.

    Args:
        app (FastAPI): The FastAPI application instance.
    """
    # [Database] Initialize database schema and tables on startup
    init_db()
    # [Telemetry] Configure span processors before the first request creates spans
    setup_telemetry()
    # [Knowledge] Re-queue document ingestions interrupted by the previous shutdown
    await resume_pending_ingestions()
    # [Evaluations] Runs live in the process that started them; a restart ends them
    fail_interrupted_runs()
    bind_event_loop(asyncio.get_running_loop())
    # [Workflows] Same lifetime as evaluations: runs end with the process that started them
    workflow_runner.fail_interrupted_runs()
    workflow_runner.bind_event_loop(asyncio.get_running_loop())
    # [Knowledge] Cached page descriptions expire after a period without use
    cache_purge = asyncio.create_task(purge_vision_cache_periodically())
    yield
    cache_purge.cancel()
    # [Telemetry] Flush batched spans so the last turns are not lost on shutdown
    shutdown_telemetry()


# [Application] Instantiate primary FastAPI app instance
app = FastAPI(
    title=settings.app_name,
    version=app_version(),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


def cors_origins(frontend_url: str, environment: str) -> list[str]:
    """Lists the browser origins allowed to call the API with the user's cookies.

    Args:
        frontend_url (str): Public address of the app (``FRONTEND_URL``).
        environment (str): Deployment profile; ``development`` also allows the local dev servers.

    Returns:
        list[str]: Origins such as ``https://ai.example.com``, without duplicates.
    """
    parts = urlsplit(frontend_url)
    origins = [f"{parts.scheme}://{parts.netloc}"] if parts.scheme and parts.netloc else []
    if environment == "development":
        origins += ["http://localhost:3000", "http://127.0.0.1:3000"]
    return list(dict.fromkeys(origins))


# [CORS] Only the app's own origin: credentials are allowed, so a wildcard would let any
# site (a sibling subdomain included) call the API with the user's refresh cookie
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(settings.frontend_url, settings.environment),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# [Security] Register rate limiter state and domain exception handlers
app.state.limiter = limiter
register_exception_handlers(app)
# [SCIM] Directories expect errors in the SCIM format, not the platform's own
app.add_exception_handler(ScimRequestError, scim_error_response)

# [Routing] Include API v1 routers
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(workspace_router, prefix=settings.api_v1_prefix)
app.include_router(audit_logs_router, prefix=settings.api_v1_prefix)
app.include_router(chat_router, prefix=settings.api_v1_prefix)
app.include_router(runs_router, prefix=settings.api_v1_prefix)
app.include_router(setup_router, prefix=settings.api_v1_prefix)
app.include_router(instance_admin_router, prefix=settings.api_v1_prefix)
app.include_router(instance_observability_router, prefix=settings.api_v1_prefix)
app.include_router(scim_router, prefix=settings.api_v1_prefix)
app.include_router(sessions_router, prefix=settings.api_v1_prefix)
app.include_router(agents_router, prefix=settings.api_v1_prefix)
app.include_router(agent_versions_router, prefix=settings.api_v1_prefix)
app.include_router(evals_router, prefix=settings.api_v1_prefix)
app.include_router(eval_runs_router, prefix=settings.api_v1_prefix)
app.include_router(workflows_router, prefix=settings.api_v1_prefix)
app.include_router(mcp_router, prefix=settings.api_v1_prefix)
app.include_router(memories_router, prefix=settings.api_v1_prefix)
# [Route Order] Before the models router, whose /{provider_id} routes would match "catalog"
app.include_router(model_catalog_router, prefix=settings.api_v1_prefix)
app.include_router(models_router, prefix=settings.api_v1_prefix)
app.include_router(tools_router, prefix=settings.api_v1_prefix)
app.include_router(attachments_router, prefix=settings.api_v1_prefix)
app.include_router(knowledge_router, prefix=settings.api_v1_prefix)
app.include_router(skills_router, prefix=settings.api_v1_prefix)
app.include_router(observability_router, prefix=settings.api_v1_prefix)
app.include_router(observability_pricing_router, prefix=settings.api_v1_prefix)


@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check() -> dict[str, Any]:
    """Health check endpoint to verify system status and environment configuration.

    Returns:
        dict[str, Any]: Dictionary containing service status, app name, and environment.
    """
    return {
        "status": "healthy",
        "app_name": settings.app_name,
        "environment": settings.environment.value,
    }
