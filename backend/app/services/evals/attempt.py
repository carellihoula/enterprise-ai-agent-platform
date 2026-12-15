"""Runs one evaluation attempt: sends a case to the agent and records what it did.

The agent runs exactly as in chat (same version resolution, model, tools, knowledge, skills
and sub-agents), but with no conversation history or memory, so each attempt is independent,
and inside the evaluation sandbox. Its LLM calls carry the attempt id, which gives its cost.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from opentelemetry.context import Context
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.engine.eval_sandbox import eval_sandbox
from app.engine.langchain_tools import build_langchain_tools_for_agent, run_agent_tool_loop
from app.engine.mcp_sessions import mcp_run_sessions
from app.engine.policies import parse_agent_policies
from app.engine.run_clock import run_time_limit
from app.engine.subagent_runner import build_delegate_tool
from app.engine.task_list import build_task_list_tool
from app.engine.trace_steps import record_trace_event
from app.models.agent import AgentRunLimits
from app.models.entities import Agent
from app.models.observability import LlmCall
from app.providers.llm.base import ChatMessage, MessageRole
from app.providers.llm.langchain_provider import LangChainModelProvider
from app.services.agent_models import build_agent_model
from app.services.agent_versions import resolve_runtime_agent
from app.services.knowledge.search import SEARCH_TOOL_NAME, build_knowledge_tools
from app.services.observability import (
    TelemetryContext,
    group_span,
    provider_display_name,
    set_telemetry_context,
)
from app.services.skills import build_skill_tools, with_skills_catalog
from app.services.subagents import with_subagents_catalog

logger = logging.getLogger(__name__)

EVAL_KIND = "eval"
JUDGE_KIND = "eval_judge"


@dataclass
class AgentOutcome:
    """What the agent produced for one case.

    Attributes:
        output (str): Final answer (empty when it failed).
        steps (list[dict[str, Any]]): Trace steps.
        limit_reached (bool): Whether a run limit stopped the agent.
        latency_ms (int): Wall-clock duration.
        retrieved (list[str]): Knowledge base passages it read.
        error (str | None): Why it could not answer.
    """

    output: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)
    limit_reached: bool = False
    latency_ms: int = 0
    retrieved: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class AttemptTarget:
    """What an attempt runs and on whose behalf.

    Attributes:
        workspace_id (str): Workspace.
        user_id (str | None): User who launched the run, for usage attribution.
        agent_id (str): Evaluated agent.
        version_id (str | None): Version to run; None runs the draft.
        block_side_effects (bool): Whether tools that may change data are blocked.
    """

    workspace_id: str
    user_id: str | None
    agent_id: str
    version_id: str | None
    block_side_effects: bool


def _retrieved_passages(steps: list[dict[str, Any]]) -> list[str]:
    """Collects the knowledge base passages the agent read, sub-agents included.

    Args:
        steps (list[dict[str, Any]]): Trace steps.

    Returns:
        list[str]: Outputs of knowledge searches.
    """
    passages: list[str] = []
    for step in steps:
        if step.get("name") == SEARCH_TOOL_NAME and step.get("status") == "done":
            passages.append(str(step.get("output") or ""))
        children = step.get("children")
        if isinstance(children, list):
            passages.extend(_retrieved_passages(children))
    return [passage for passage in passages if passage.strip()]


async def run_agent_on_case(
    target: AttemptTarget, result_id: str, question: str, parent: Context | None = None
) -> AgentOutcome:
    """Runs the agent on one question and records its answer and trajectory.

    Must run in its own asyncio task: it sets the telemetry context of the attempt.

    Args:
        target (AttemptTarget): What to run.
        result_id (str): Attempt id, stored on its LLM calls.
        question (str): Case question.
        parent (Context | None, optional): Trace context of the attempt, so the agent's
            calls nest under it. Defaults to None.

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
                .filter(Agent.id == target.agent_id, Agent.workspace_id == target.workspace_id)
                .first()
            )
            if record is None:
                outcome.error = "The agent no longer exists."
                return outcome
            runtime = resolve_runtime_agent(
                db, record, use_draft=target.version_id is None, version_id=target.version_id
            )
            agent = runtime.agent
            system_prompt = with_subagents_catalog(
                with_skills_catalog(agent.instructions, runtime.skills), runtime.subagents
            )
            model = build_agent_model(db, agent, system_prompt)
            provider_config = model.provider_config
            set_telemetry_context(
                TelemetryContext(
                    workspace_id=target.workspace_id,
                    user_id=target.user_id,
                    agent_id=agent.id,
                    agent_version_id=runtime.version_id,
                    eval_result_id=result_id,
                    kind=EVAL_KIND,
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
            with (
                eval_sandbox(block_side_effects=target.block_side_effects),
                group_span(
                    f"invoke_agent {agent.name}",
                    "agent",
                    "AGENT",
                    {"gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": agent.name},
                ),
            ):
                async with run_time_limit(limits.timeout_seconds):
                    await drive_agent(
                        db, runtime, model.provider, system_prompt, question, limits, outcome
                    )
    except TimeoutError:
        outcome.error = "The agent did not answer within its time limit."
    except Exception as exc:
        logger.warning("[Evals] Attempt %s failed: %s", result_id, exc)
        outcome.error = f"The agent failed: {exc}"
    finally:
        db.close()
        outcome.latency_ms = int((time.monotonic() - started) * 1000)
    outcome.retrieved = _retrieved_passages(outcome.steps)
    return outcome


async def drive_agent(
    db: Session,
    runtime: Any,
    provider: Any,
    system_prompt: str | None,
    question: str,
    limits: AgentRunLimits,
    outcome: AgentOutcome,
) -> None:
    """Runs the agent's tool loop, filling the outcome as events arrive.

    Args:
        db (Session): Database session.
        runtime (Any): Resolved runtime agent.
        provider (Any): Model provider.
        system_prompt (str | None): System prompt.
        question (str): Case question.
        limits (AgentRunLimits): Run limits of the agent.
        outcome (AgentOutcome): Outcome being filled.
    """
    agent = runtime.agent
    messages = [ChatMessage(role=MessageRole.USER, content=question)]
    if not isinstance(provider, LangChainModelProvider):
        response = await provider.generate(messages=messages, system_instruction=system_prompt)
        outcome.output = response.content
        return
    tools = await build_langchain_tools_for_agent(agent, db)
    tools.extend(build_knowledge_tools(db, agent))
    tools.extend(build_skill_tools(runtime.skills))
    delegate = build_delegate_tool(
        runtime.subagents,
        agent.workspace_id,
        versions=runtime.subagent_versions,
        use_draft=runtime.use_draft,
    )
    if delegate is not None:
        tools.append(delegate)
    if tools:
        tools.append(build_task_list_tool())
    lc_messages = provider._format_messages(messages, system_prompt)
    if not tools:
        response = await provider.chat_model.ainvoke(lc_messages)
        outcome.output = LangChainModelProvider._extract_text_content(response.content)
        return
    parts: list[str] = []
    async for evt in run_agent_tool_loop(
        provider.chat_model,
        lc_messages,
        tools,
        max_iterations=limits.max_steps,
        policy=parse_agent_policies(agent.policies),
        allow_hitl=False,
        token_budget=limits.max_tokens,
    ):
        evt_type = evt.get("type")
        if evt_type == "token":
            parts.append(str(evt.get("delta_content", "")))
        elif evt_type == "limit_reached":
            outcome.limit_reached = True
        else:
            record_trace_event(outcome.steps, evt)
    outcome.output = "".join(parts).strip()


@dataclass
class AttemptUsage:
    """Usage of the model calls of one attempt.

    Attributes:
        llm_calls (int): Calls of the agent and its sub-agents.
        input_tokens (int): Their input tokens.
        output_tokens (int): Their output tokens.
        agent_cost_usd (float | None): Their cost; None when no call has a price.
        judge_cost_usd (float | None): Cost of the judge calls; None when unpriced.
    """

    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    agent_cost_usd: float | None = None
    judge_cost_usd: float | None = None


def attempt_usage(db: Session, result_id: str) -> AttemptUsage:
    """Sums the model calls recorded for one attempt.

    Args:
        db (Session): Database session.
        result_id (str): Attempt id.

    Returns:
        AttemptUsage: Calls, tokens and costs, split between the agent and the judge.
    """
    rows = (
        db.query(
            LlmCall.kind,
            func.count(LlmCall.id),
            func.coalesce(func.sum(LlmCall.input_tokens), 0),
            func.coalesce(func.sum(LlmCall.output_tokens), 0),
            func.sum(LlmCall.cost_usd),
        )
        .filter(LlmCall.eval_result_id == result_id)
        .group_by(LlmCall.kind)
        .all()
    )
    usage = AttemptUsage()
    for kind, calls, input_tokens, output_tokens, cost in rows:
        cost_value = float(cost) if cost is not None else None
        if kind == JUDGE_KIND:
            usage.judge_cost_usd = _add_cost(usage.judge_cost_usd, cost_value)
            continue
        # [Sub-agents] Delegated calls keep their own kind but count as the agent's work
        usage.llm_calls += int(calls)
        usage.input_tokens += int(input_tokens)
        usage.output_tokens += int(output_tokens)
        usage.agent_cost_usd = _add_cost(usage.agent_cost_usd, cost_value)
    return usage


def _add_cost(total: float | None, value: float | None) -> float | None:
    """Adds two costs where None means unpriced.

    Args:
        total (float | None): Running total.
        value (float | None): Cost to add.

    Returns:
        float | None: Sum, or None when both are unpriced.
    """
    if value is None:
        return total
    return (total or 0.0) + value
