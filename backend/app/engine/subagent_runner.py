"""Runs delegated tasks on sub-agents.

A chat agent calls the ``delegate_task`` tool with a sub-agent name and a self-contained task.
The sub-agent runs its own tool loop with a fresh context (its instructions and the task, never
the conversation), within its step and time limits, and only its final result goes back to the
delegating agent. Its tool events are streamed to the user, nested under the delegation step.
"""

import logging
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.core.database import SessionLocal
from app.engine.langchain_tools import (
    EVENT_STREAM_KEY,
    build_langchain_tools_for_agent,
    run_agent_tool_loop,
)
from app.engine.mcp_sessions import mcp_run_sessions
from app.engine.policies import parse_agent_policies
from app.engine.run_clock import run_time_limit
from app.models.agent import SubagentSettings
from app.models.entities import Agent
from app.providers.llm.base import ChatMessage, MessageRole
from app.providers.llm.langchain_provider import LangChainModelProvider
from app.services.agent_models import build_agent_model
from app.services.agent_versions import resolve_runtime_agent
from app.services.knowledge.search import build_knowledge_tools
from app.services.observability import (
    error_description,
    group_span,
    mark_span_failed,
    provider_display_name,
    set_span_io,
    telemetry_scope,
)
from app.services.skills import build_skill_tools, with_skills_catalog
from app.services.subagents import DELEGATE_TOOL, SUBAGENT_KIND, subagent_settings_of

logger = logging.getLogger(__name__)

# [Forwarded Events] The sub-agent's thinking, text and tool calls are shown live, nested
# under its delegation step; only its final result goes back to the delegating agent
_FORWARDED_EVENTS = frozenset(
    {"tool_start", "tool_end", "approval_required", "think_delta", "token", "tool_preparing"}
)

_SUBAGENT_GUIDANCE = (
    "You are a sub-agent. Another agent delegated one task to you; no person reads your "
    "intermediate messages. Complete the task with your tools, then reply with the final "
    "result only: complete, self-contained, and based on what you verified. If you could not "
    "complete it, say what is missing and what you found."
)


@dataclass
class SubagentRun:
    """A prepared sub-agent run, ready to stream.

    Attributes:
        name (str): Sub-agent name.
        settings (SubagentSettings): Step and time limits.
        provider (LangChainModelProvider): Model the sub-agent runs on.
        system_prompt (str): Sub-agent system prompt.
        tools (list[StructuredTool]): Tools of the sub-agent.
        policy_source (Any): Raw policies of the sub-agent.
        telemetry (dict[str, Any]): Usage attribution overrides for its LLM calls.
    """

    name: str
    settings: SubagentSettings
    provider: LangChainModelProvider
    system_prompt: str
    tools: list[StructuredTool]
    policy_source: Any
    telemetry: dict[str, Any]


def _system_prompt(agent: Agent, settings: SubagentSettings, skills_prompt: str | None) -> str:
    """Builds a sub-agent system prompt.

    Args:
        agent (Agent): Sub-agent record.
        settings (SubagentSettings): Its settings, for the expected output format.
        skills_prompt (str | None): Instructions with the skills catalog appended.

    Returns:
        str: System prompt.
    """
    parts = [skills_prompt or agent.instructions or "", _SUBAGENT_GUIDANCE]
    if settings.output_format.strip():
        parts.append(f"Expected result format:\n{settings.output_format.strip()}")
    return "\n\n".join(part for part in parts if part.strip())


async def prepare_subagent_run(
    subagent_id: str,
    workspace_id: str,
    version_id: str | None = None,
    use_draft: bool = False,
) -> SubagentRun:
    """Loads a sub-agent and builds its model and tools.

    Args:
        subagent_id (str): Sub-agent UUID.
        workspace_id (str): Workspace of the delegating agent.
        version_id (str | None, optional): Version pinned by the delegating agent's published
            version; None runs the sub-agent's active version. Defaults to None.
        use_draft (bool, optional): Run the sub-agent draft (editor test runs). Defaults to
            False.

    Returns:
        SubagentRun: Prepared run.

    Raises:
        ValueError: If the sub-agent does not exist in the workspace or its model provider
            cannot run tools.
    """
    db = SessionLocal()
    try:
        # [Tenant Isolation] Re-checked at run time: the link may be stale or forged
        record = (
            db.query(Agent)
            .filter(
                Agent.id == subagent_id,
                Agent.workspace_id == workspace_id,
                Agent.kind == SUBAGENT_KIND,
            )
            .first()
        )
        if record is None:
            raise ValueError("This sub-agent no longer exists.")
        runtime = resolve_runtime_agent(db, record, use_draft=use_draft, version_id=version_id)
        agent = runtime.agent
        settings = subagent_settings_of(agent)
        skills = runtime.skills
        system_prompt = _system_prompt(
            agent, settings, with_skills_catalog(agent.instructions, skills)
        )
        model = build_agent_model(db, agent, system_prompt)
        if not isinstance(model.provider, LangChainModelProvider):
            raise ValueError(f"The model provider of '{agent.name}' cannot run tools.")
        tools = await build_langchain_tools_for_agent(agent, db)
        tools.extend(build_knowledge_tools(db, agent))
        tools.extend(build_skill_tools(skills))
        provider_config = model.provider_config
        return SubagentRun(
            name=agent.name,
            settings=settings,
            provider=model.provider,
            system_prompt=system_prompt,
            tools=tools,
            policy_source=agent.policies,
            telemetry={
                "kind": "subagent",
                "agent_id": agent.id,
                "agent_version_id": runtime.version_id,
                "provider_config_id": provider_config.id if provider_config else None,
                "provider_name": (
                    provider_display_name(provider_config) if provider_config else agent.provider_id
                ),
            },
        )
    finally:
        db.close()


async def _run_events(run: SubagentRun, task: str) -> AsyncGenerator[dict[str, Any], None]:
    """Streams the events of a prepared run, ending with a ``result`` event.

    Args:
        run (SubagentRun): Prepared run.
        task (str): Delegated task.

    Yields:
        dict[str, Any]: Forwarded tool events, then ``{"type": "result", "output": str}``.
    """
    messages = run.provider._format_messages(
        [ChatMessage(role=MessageRole.USER, content=task)], run.system_prompt
    )
    final_text = ""
    if not run.tools:
        response = await run.provider.chat_model.ainvoke(messages)
        final_text = LangChainModelProvider._extract_text_content(response.content)
    else:
        async for evt in run_agent_tool_loop(
            run.provider.chat_model,
            messages,
            run.tools,
            max_iterations=run.settings.max_steps,
            policy=parse_agent_policies(run.policy_source),
            allow_hitl=True,
            # [Exfiltration Guard] Outside content read by the delegating run guards this one
            inherit_untrusted_state=True,
        ):
            evt_type = evt.get("type")
            if evt_type == "token":
                final_text += str(evt.get("delta_content", ""))
            elif evt_type == "tool_start":
                # [Final Result] Text written before a tool call is a preamble, not the result
                final_text = ""
            if evt_type in _FORWARDED_EVENTS:
                yield evt
    yield {"type": "result", "output": final_text.strip() or "The sub-agent returned no result."}


async def stream_subagent_task(
    subagent_id: str,
    workspace_id: str,
    task: str,
    version_id: str | None = None,
    use_draft: bool = False,
) -> AsyncGenerator[dict[str, Any], None]:
    """Runs one delegated task and streams its events.

    Must run in its own asyncio task: the usage attribution it sets would otherwise leak into
    the delegating agent between yields.

    Args:
        subagent_id (str): Sub-agent UUID.
        workspace_id (str): Workspace of the delegating agent.
        task (str): Self-contained task.
        version_id (str | None, optional): Pinned sub-agent version. Defaults to None.
        use_draft (bool, optional): Run the sub-agent draft. Defaults to False.

    Yields:
        dict[str, Any]: Forwarded tool events, then a ``result`` event with ``output`` and
        ``ok``.
    """
    # [Own Sessions] A sub-agent never shares MCP connections (e.g. a browser) with the agent
    # or with sub-agents running in parallel; they close when its task ends
    async with mcp_run_sessions():
        try:
            run = await prepare_subagent_run(subagent_id, workspace_id, version_id, use_draft)
        except Exception as exc:
            logger.warning(f"[Sub-agent] Could not start '{subagent_id}': {exc}")
            yield {"type": "result", "output": f"Sub-agent could not start: {exc}", "ok": False}
            return
        # [Trace Tree] The sub-agent's calls nest under its own agent span, so the export
        # tool shows the delegation as one step instead of mixing it with the main agent's
        with (
            telemetry_scope(**run.telemetry),
            group_span(
                f"invoke_agent {run.name}",
                "agent",
                "AGENT",
                {
                    "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": run.name,
                    "platform.subagent": True,
                },
            ) as agent_span,
        ):
            set_span_io(agent_span, input_text=task)
            try:
                async with run_time_limit(run.settings.timeout_seconds):
                    async for evt in _run_events(run, task):
                        if evt["type"] == "result":
                            set_span_io(agent_span, output_text=str(evt.get("output") or ""))
                            yield {**evt, "ok": True}
                            return
                        yield evt
            except TimeoutError:
                mark_span_failed(agent_span, f"Stopped after {run.settings.timeout_seconds} s")
                yield {
                    "type": "result",
                    "output": (
                        f"Sub-agent '{run.name}' stopped after {run.settings.timeout_seconds} s "
                        "without finishing the task."
                    ),
                    "ok": False,
                }
            except Exception as exc:
                logger.warning(f"[Sub-agent] '{run.name}' failed: {exc}")
                mark_span_failed(agent_span, error_description(exc))
                yield {
                    "type": "result",
                    "output": f"Sub-agent '{run.name}' failed: {exc}",
                    "ok": False,
                }


class _DelegateArgs(BaseModel):
    """Arguments of the delegation tool."""

    subagent: str = Field(..., description="Exact name of the sub-agent to delegate to")
    task: str = Field(
        ...,
        description=(
            "Complete, self-contained task: the sub-agent does not see the conversation, so "
            "include every detail it needs and the result you expect"
        ),
    )


def build_delegate_tool(
    subagents: list[Agent],
    workspace_id: str,
    versions: dict[str, str | None] | None = None,
    use_draft: bool = False,
) -> StructuredTool | None:
    """Builds the ``delegate_task`` tool for the sub-agents of a chat agent.

    The tool carries an event stream factory in its metadata, which the tool loop uses to
    stream nested events and run several delegations in parallel. Its plain coroutine is the
    fallback for non-streaming turns.

    Args:
        subagents (list[Agent]): Sub-agents the agent may delegate to.
        workspace_id (str): Workspace of the delegating agent.
        versions (dict[str, str | None] | None, optional): Version pinned per sub-agent id by
            the delegating agent's published version. Defaults to None (active versions).
        use_draft (bool, optional): Run sub-agent drafts (editor test runs). Defaults to
            False.

    Returns:
        StructuredTool | None: The tool, or None without sub-agents.
    """
    if not subagents:
        return None
    pins = versions or {}
    ids_by_name: dict[str, str] = {}
    for sub in subagents:
        ids_by_name.setdefault(sub.name, sub.id)

    def _resolve(subagent: str) -> str | None:
        return ids_by_name.get(subagent) or next(
            (sid for name, sid in ids_by_name.items() if name.lower() == subagent.strip().lower()),
            None,
        )

    async def stream(args: dict[str, Any]) -> AsyncGenerator[dict[str, Any], None]:
        name = str(args.get("subagent", ""))
        subagent_id = _resolve(name)
        if subagent_id is None:
            yield {
                "type": "result",
                "output": f"Unknown sub-agent '{name}'. Available: {', '.join(ids_by_name)}.",
                "ok": False,
            }
            return
        async for evt in stream_subagent_task(
            subagent_id,
            workspace_id,
            str(args.get("task", "")),
            version_id=pins.get(subagent_id),
            use_draft=use_draft,
        ):
            yield evt

    async def run(subagent: str, task: str) -> str:
        result = "The sub-agent returned no result."
        async for evt in stream({"subagent": subagent, "task": task}):
            if evt.get("type") == "result":
                result = str(evt.get("output", ""))
        return result

    stream_factory: Callable[[dict[str, Any]], AsyncGenerator[dict[str, Any], None]] = stream
    names = ", ".join(ids_by_name)
    return StructuredTool(
        name=DELEGATE_TOOL,
        description=(
            f"Delegate a self-contained task to a sub-agent ({names}) and get its final result. "
            "Call it several times in one turn to run independent tasks in parallel."
        ),
        args_schema=_DelegateArgs,
        coroutine=run,
        metadata={EVENT_STREAM_KEY: stream_factory},
    )
