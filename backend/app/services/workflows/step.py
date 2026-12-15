"""Runs one agent step of a workflow.

The agent runs as in chat: its published version, model, tools, knowledge, skills and
sub-agents, with no conversation history. Unlike evaluations there is no sandbox, since a
workflow is real work. Nobody watches a background run, so tools that need an approval are
refused rather than left waiting.
"""

import logging
import time

from opentelemetry.context import Context

from app.core.database import SessionLocal
from app.engine.mcp_sessions import mcp_run_sessions
from app.engine.run_clock import run_time_limit
from app.models.agent import AgentRunLimits
from app.models.entities import Agent
from app.services.agent_models import build_agent_model
from app.services.agent_versions import resolve_runtime_agent
from app.services.evals.attempt import AgentOutcome, drive_agent
from app.services.observability import (
    TelemetryContext,
    group_span,
    mark_span_failed,
    provider_display_name,
    set_span_io,
    set_telemetry_context,
)
from app.services.skills import with_skills_catalog
from app.services.subagents import with_subagents_catalog

logger = logging.getLogger(__name__)

WORKFLOW_KIND = "workflow"


async def run_agent_step(
    workspace_id: str,
    user_id: str | None,
    agent_id: str,
    message: str,
    parent: Context | None = None,
) -> AgentOutcome:
    """Sends one message to the published version of an agent and returns its answer.

    Must run in its own asyncio task: it sets the telemetry context of the step.

    Args:
        workspace_id (str): Workspace of the workflow.
        user_id (str | None): User who launched the run, for usage attribution.
        agent_id (str): Agent of the step.
        message (str): Rendered step prompt.
        parent (Context | None, optional): Trace context of the workflow run, so the step
            nests under it. Defaults to None.

    Returns:
        AgentOutcome: Answer, steps and timing; ``error`` is set when the agent failed.
    """
    outcome = AgentOutcome()
    started = time.monotonic()
    db = SessionLocal()
    try:
        async with mcp_run_sessions():
            record = (
                db.query(Agent)
                .filter(Agent.id == agent_id, Agent.workspace_id == workspace_id)
                .first()
            )
            if record is None:
                outcome.error = "The agent no longer exists."
                return outcome
            if record.active_version_id is None:
                outcome.error = f"Publish the agent {record.name} before using it in a workflow."
                return outcome
            runtime = resolve_runtime_agent(db, record)
            agent = runtime.agent
            system_prompt = with_subagents_catalog(
                with_skills_catalog(agent.instructions, runtime.skills), runtime.subagents
            )
            model = build_agent_model(db, agent, system_prompt)
            provider_config = model.provider_config
            set_telemetry_context(
                TelemetryContext(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    agent_id=agent.id,
                    agent_version_id=runtime.version_id,
                    kind=WORKFLOW_KIND,
                    otel_parent=parent,
                    provider_config_id=provider_config.id if provider_config else None,
                    provider_name=(
                        provider_display_name(provider_config)
                        if provider_config
                        else agent.provider_id
                    ),
                )
            )
            limits = AgentRunLimits.model_validate(
                agent.run_limits if isinstance(agent.run_limits, dict) else {}
            )
            with group_span(
                f"invoke_agent {agent.name}",
                "agent",
                "AGENT",
                {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": agent.name},
            ) as step_span:
                set_span_io(step_span, input_text=message)
                try:
                    async with run_time_limit(limits.timeout_seconds):
                        await drive_agent(
                            db, runtime, model.provider, system_prompt, message, limits, outcome
                        )
                finally:
                    set_span_io(step_span, output_text=outcome.output)
                    if outcome.error:
                        mark_span_failed(step_span, outcome.error)
    except TimeoutError:
        outcome.error = "The agent did not answer within its time limit."
    except Exception as exc:
        logger.warning("[Workflows] Step of agent %s failed: %s", agent_id, exc)
        outcome.error = f"The agent failed: {exc}"
    finally:
        db.close()
        outcome.latency_ms = int((time.monotonic() - started) * 1000)
    if outcome.error is None and not outcome.output:
        outcome.error = "The agent returned an empty answer."
    return outcome
