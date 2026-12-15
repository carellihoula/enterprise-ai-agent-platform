"""API endpoints for synchronous and streaming chat interactions.

This module provides the /chat and /chat/stream FastAPI endpoints for interacting
with LLM providers behind the ModelProvider abstraction layer.
"""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from dataclasses import replace
from typing import Annotated, Any, Literal, cast

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.agents import can_view_agent
from app.core.audit import record_audit_event
from app.core.auth import AuthContext, get_auth_context, require_permission
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.errors import DomainError
from app.core.permissions import Permission
from app.core.rate_limit import get_rate_limit_key, limiter
from app.core.security import decrypt_api_key
from app.engine.langchain_tools import (
    build_builtin_structured_tool,
    build_langchain_tools_for_agent,
    run_agent_tool_loop,
)
from app.engine.long_term_memory import consolidate_turn_memories, format_long_term_memory_block
from app.engine.mcp_sessions import McpRunSessions, use_mcp_sessions
from app.engine.policies import (
    AgentPolicyConfig,
    approval_manager,
    parse_agent_policies,
    redact_sensitive_data,
)
from app.engine.short_term_memory import (
    build_short_term_context,
    extract_working_state_updates,
    maybe_update_rolling_summary,
    prompt_budget_for,
    resolve_history_token_budget,
)
from app.engine.subagent_runner import build_delegate_tool
from app.engine.task_list import build_task_list_tool
from app.engine.tool_outputs import recent_tool_results_block
from app.engine.trace_steps import record_trace_event
from app.models.agent import AgentRunLimits
from app.models.entities import Agent, ChatAttachment
from app.models.runs import ToolApproval
from app.providers.llm.base import (
    ChatMessage,
    MessageRole,
    ModelConfig,
    ModelProvider,
    ModelResponse,
)
from app.providers.llm.langchain_provider import LangChainModelProvider, ProviderAdapterRegistry
from app.services.agent_models import find_provider_config as _find_provider_config
from app.services.agent_runs import TurnState, start_run, stream_run
from app.services.agent_versions import RuntimeAgent, resolve_runtime_agent
from app.services.attachment_service import (
    MAX_ATTACHMENTS_PER_MESSAGE,
    format_attached_file_prompt,
    get_attachment_base64_data_uri,
)
from app.services.knowledge.search import build_knowledge_tools
from app.services.memory_service import MemoryService
from app.services.observability import (
    TelemetryContext,
    end_span,
    provider_display_name,
    set_telemetry_context,
    set_turn_io,
    start_turn_span,
    telemetry_scope,
)
from app.services.session_context import record_context_snapshot
from app.services.session_service import SessionService
from app.services.skills import build_skill_tools, with_skills_catalog
from app.services.subagents import with_subagents_catalog

logger = logging.getLogger(__name__)
_BACKGROUND_MEMORY_TASKS: set[asyncio.Task[Any]] = set()
_SESSION_MEMORY_LOCKS: dict[str, asyncio.Lock] = {}


def session_memory_lock(session_id: str) -> asyncio.Lock:
    """Returns the lock that serializes a conversation's summary and memory updates.

    Rewinding or resetting a conversation takes it too, so a summary written in the
    background never reintroduces messages that were just removed.

    Args:
        session_id (str): Conversation UUID.

    Returns:
        asyncio.Lock: The conversation's lock.
    """
    return _SESSION_MEMORY_LOCKS.setdefault(session_id, asyncio.Lock())


router = APIRouter(prefix="/chat", tags=["Chat"])
settings = get_settings()


class ChatRequest(BaseModel):
    """Data model representing a request payload for chat completion endpoints.

    Attributes:
        messages (list[ChatMessage]): Conversation history messages.
        provider_name (str): Identifier of the model provider (e.g., openai, gemini, anthropic, custom).
        model_name (str): Model version identifier.
        temperature (float): Sampling temperature value between 0.0 and 2.0.
        max_tokens (int | None): Optional upper bound on completion tokens.
        system_instruction (str | None): Optional system prompt instructions.
        session_id (str | None): Optional conversation session UUID for message persistence.
        api_key (str | None): Optional client-provided API key for the selected provider.
        base_url (str | None): Optional client-provided custom base URL (e.g., Ollama or vLLM).
    """

    messages: list[ChatMessage] = Field(
        default_factory=list, description="Conversation history messages"
    )
    provider_name: str = Field(default="openai", description="Model provider identifier")
    model_name: str = Field(default="", description="Target model version identifier")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: int | None = Field(default=None, description="Max completion tokens limit")
    enable_reasoning: bool | None = Field(
        default=None,
        description="Optional override to request native reasoning/thinking tokens",
    )
    reasoning_effort: Literal["low", "medium", "high"] | None = Field(
        default=None,
        description="Optional override for reasoning depth (low, medium, high)",
    )
    system_instruction: str | None = Field(default=None, description="System prompt instructions")
    session_id: str | None = Field(default=None, description="Optional session ID for persistence")
    agent_id: str | None = Field(default=None, description="Optional target agent identifier")
    assistant_id: str | None = Field(default=None, description="Deprecated alias for agent_id")
    api_key: str | None = Field(default=None, description="Optional client API key")
    base_url: str | None = Field(default=None, description="Optional custom base URL endpoint")
    attachment_ids: list[str] = Field(
        default_factory=list,
        description="Optional uploaded attachment UUIDs attached to the latest user turn",
    )


class ChatResponse(BaseModel):
    """Data model representing a synchronous chat completion API response.

    Attributes:
        content (str): The generated response text.
        provider_name (str): Identifier of the model provider used.
        model_name (str): Model version used.
        usage (dict[str, int]): Token usage breakdown dictionary.
        finish_reason (str | None): Termination reason for generation.
        session_id (str | None): Associated session ID if persistence is enabled.
    """

    content: str = Field(description="Generated response text")
    provider_name: str = Field(description="Provider identifier used")
    model_name: str = Field(description="Model version used")
    usage: dict[str, int] = Field(default_factory=dict, description="Token usage statistics")
    finish_reason: str | None = Field(default="stop", description="Termination reason")
    session_id: str | None = Field(default=None, description="Associated session ID if persisted")


def _get_provider(
    provider_name: str,
    model_name: str = "",
    api_key: str | None = None,
    base_url: str | None = None,
    temperature: float = 0.7,
    max_tokens: int | None = None,
    system_instruction: str | None = None,
    enable_reasoning: bool = False,
    reasoning_effort: Literal["low", "medium", "high"] = "medium",
    default_headers: dict[str, str] | None = None,
) -> ModelProvider:
    """Factory helper to instantiate a concrete ModelProvider instance via ProviderAdapterRegistry.

    Args:
        provider_name (str): Name of the target provider.
        model_name (str): Target model identifier.
        api_key (str | None): Optional client-supplied API key.
        base_url (str | None): Optional client-supplied Base URL endpoint.
        temperature (float): Sampling temperature value.
        max_tokens (int | None): Max token generation limit.
        system_instruction (str | None): Optional system prompt text.
        enable_reasoning (bool): Whether to request native reasoning/thinking tokens.
        reasoning_effort (Literal["low", "medium", "high"]): Reasoning depth level.

    Returns:
        ModelProvider: Instantiated model provider.
    """
    config = ModelConfig(
        provider_id=provider_name,
        model_name=model_name,
        temperature=temperature,
        max_tokens=max_tokens,
        enable_reasoning=enable_reasoning,
        reasoning_effort=reasoning_effort,
        system_prompt=system_instruction,
        base_url=base_url,
        api_key=api_key,
        provider_params={"default_headers": default_headers} if default_headers else {},
    )
    return ProviderAdapterRegistry.get_provider(config)


class ProviderModelsResponse(BaseModel):
    """Response model listing available models for a provider."""

    provider_name: str = Field(description="Canonical provider name")
    models: list[str] = Field(description="Available model identifiers")


@router.get("/models", response_model=list[ProviderModelsResponse], status_code=status.HTTP_200_OK)
async def list_available_models(
    _ctx: Annotated[AuthContext, Depends(get_auth_context)],
) -> list[ProviderModelsResponse]:
    """Endpoint listing all supported providers with empty model catalogs.

    Returns:
        list[ProviderModelsResponse]: List of provider objects with empty model lists.
    """
    supported_providers = [
        "openai",
        "anthropic",
        "gemini",
        "mistral",
        "groq",
        "openrouter",
    ]
    # [No Predefined Models] Catalogs start empty; users register model IDs on each assistant
    return [
        ProviderModelsResponse(provider_name=provider_name, models=[])
        for provider_name in supported_providers
    ]


def _prepare_messages_context(
    request_messages: list[ChatMessage],
    session_id: str | None,
    db: Session,
    *,
    model_name: str | None = None,
    provider_id: str | None = None,
    system_prompt: str | None = None,
    tools: list[Any] | None = None,
    max_output_tokens: int | None = None,
    agent_id: str | None = None,
    workspace_id: str | None = None,
    user_id: str | None = None,
    memory_sink: list[Any] | None = None,
) -> tuple[list[ChatMessage], str | None, int]:
    """Prepares conversation history using the sentinel, long-term memory, working state, and summary.

    Args:
        request_messages (list[ChatMessage]): User-provided payload messages.
        session_id (str | None): Optional existing session UUID.
        db (Session): Database session instance.
        model_name (str | None, optional): Active LLM model identifier for window sizing.
        provider_id (str | None, optional): Provider of the model, to find its context window.
        system_prompt (str | None, optional): Sanctuarized base system instructions.
        tools (list[Any] | None, optional): Bound tools whose schemas consume prompt tokens.
        max_output_tokens (int | None, optional): Requested max completion tokens.
        agent_id (str | None, optional): Active Agent UUID for long-term memory scoping.
        workspace_id (str | None, optional): Active workspace; scopes memories and sessions.
        user_id (str | None, optional): Active user; scopes memories and sessions.
        memory_sink (list[Any] | None, optional): Receives the retrieved long-term memories,
            for the context snapshot.

    Returns:
        tuple[list[ChatMessage], str | None, int]: Context messages array, validated session ID,
            and computed short-term history token budget.

    Raises:
        DomainError: 404 for another user's conversation, 409 when the conversation belongs to
            another agent.
    """
    latest_user_query = next(
        (m.content for m in reversed(request_messages) if m.role == MessageRole.USER),
        "",
    )
    lt_block: str | None = None
    try:
        lt_memories = MemoryService(db).retrieve_relevant_memories(
            query=latest_user_query,
            agent_id=agent_id,
            limit=6,
            workspace_id=workspace_id,
            user_id=user_id,
        )
        lt_block = format_long_term_memory_block(lt_memories)
        if memory_sink is not None and lt_block:
            memory_sink.extend(lt_memories)
    except Exception as exc:
        logger.warning(f"[LongTermMemory] Retrieval failed: {exc}")

    effective_system_prompt = (
        f"{system_prompt or ''}\n\n{lt_block}".strip() if lt_block else system_prompt
    )
    history_budget = resolve_history_token_budget(
        model_name=model_name,
        prompt_budget_tokens=prompt_budget_for(provider_id, model_name),
        system_prompt=effective_system_prompt,
        tools=tools,
        request_messages=request_messages,
        max_output_tokens=max_output_tokens,
    )
    if not session_id:
        base_msgs = (
            [ChatMessage(role=MessageRole.SYSTEM, content=lt_block), *request_messages]
            if lt_block
            else request_messages
        )
        return base_msgs, None, history_budget

    service = SessionService(db)
    # [Validation] Fetch session and enforce workspace + user ownership
    session = service.get_session(session_id)
    if (workspace_id and session.workspace_id != workspace_id) or (
        user_id and session.user_id != user_id
    ):
        raise DomainError(f"Session with id '{session_id}' not found.", status_code=404)
    # [One Agent] A conversation keeps the agent it started with: another agent would inherit
    # answers, tool results and documents produced under different instructions and access
    if agent_id and session.agent_id and session.agent_id != agent_id:
        raise DomainError(
            message="This conversation belongs to another agent. Start a new conversation to talk to this one.",
            error_code="CONVERSATION_AGENT_MISMATCH",
            status_code=409,
        )
    if agent_id and not session.agent_id:
        session.agent_id = agent_id
        db.commit()

    historical_messages = [
        ChatMessage(role=MessageRole(m.role), content=m.content) for m in session.messages
    ]
    working_state = session.working_state or None
    history_budget = resolve_history_token_budget(
        model_name=model_name,
        prompt_budget_tokens=prompt_budget_for(provider_id, model_name),
        system_prompt=effective_system_prompt,
        tools=tools,
        request_messages=request_messages,
        working_state=working_state,
        max_output_tokens=max_output_tokens,
    )

    # [Short-Term Memory] Combine rolling summary, working state, bounded history, and new messages
    full_messages = build_short_term_context(
        historical_messages=historical_messages,
        request_messages=request_messages,
        rolling_summary=session.rolling_summary,
        summary_message_count=session.summary_message_count,
        working_state=working_state,
        max_history_tokens=history_budget,
    )
    # [Tool Memory] What the tools found in the last turns, so the agent does not redo them
    # [Start Fresh] Turns the user cleared from the context never come back through their tools
    tools_block = recent_tool_results_block(
        [
            m.trace_steps or []
            for m in session.messages[session.context_start or 0 :]
            if m.role == MessageRole.ASSISTANT.value
        ]
    )
    if tools_block:
        full_messages = [ChatMessage(role=MessageRole.SYSTEM, content=tools_block), *full_messages]
    if lt_block:
        full_messages = [ChatMessage(role=MessageRole.SYSTEM, content=lt_block), *full_messages]
    return full_messages, session.id, history_budget


async def _run_background_memory_maintenance(
    session_id: str,
    agent_id: str | None,
    user_text: str,
    assistant_content: str,
    trace_steps: list[dict[str, Any]] | None,
    provider: ModelProvider,
    history_budget: int | None,
    message_count: int,
) -> None:
    """Runs rolling-summary compression and long-term memory consolidation asynchronously.

    Args:
        session_id (str): Target conversation session UUID string.
        agent_id (str | None): Active Agent UUID scoping long-term memories.
        user_text (str): Latest user message text.
        assistant_content (str): Final generated assistant response text.
        trace_steps (list[dict[str, Any]] | None): Recorded reasoning/tool steps.
        provider (ModelProvider): Active LLM provider used for summarization/consolidation.
        history_budget (int | None): Sentinel-computed history token budget.
        message_count (int): Total persisted message count for periodic batch cadence.
    """
    lock = session_memory_lock(session_id)
    # [Usage Attribution] Summaries and memory extraction are billed LLM calls too; tag them
    # so dashboards separate them from user-facing chat calls
    with telemetry_scope(kind="memory_maintenance"):
        await _run_memory_maintenance_steps(
            lock=lock,
            session_id=session_id,
            agent_id=agent_id,
            user_text=user_text,
            assistant_content=assistant_content,
            trace_steps=trace_steps,
            provider=provider,
            history_budget=history_budget,
            message_count=message_count,
        )


async def _run_memory_maintenance_steps(
    lock: asyncio.Lock,
    session_id: str,
    agent_id: str | None,
    user_text: str,
    assistant_content: str,
    trace_steps: list[dict[str, Any]] | None,
    provider: ModelProvider,
    history_budget: int | None,
    message_count: int,
) -> None:
    """Executes rolling-summary and long-term memory steps under the session lock.

    Args:
        lock (asyncio.Lock): Per-session lock serializing maintenance runs.
        session_id (str): Target conversation session UUID string.
        agent_id (str | None): Active Agent UUID scoping long-term memories.
        user_text (str): Latest user message text.
        assistant_content (str): Final generated assistant response text.
        trace_steps (list[dict[str, Any]] | None): Recorded reasoning/tool steps.
        provider (ModelProvider): Active LLM provider used for summarization/consolidation.
        history_budget (int | None): Sentinel-computed history token budget.
        message_count (int): Total persisted message count for periodic batch cadence.
    """
    async with lock:
        bg_db = SessionLocal()
        try:
            try:
                if history_budget is not None:
                    await maybe_update_rolling_summary(
                        session_id=session_id,
                        db=bg_db,
                        provider=provider,
                        max_history_tokens=history_budget,
                    )
                else:
                    await maybe_update_rolling_summary(
                        session_id=session_id, db=bg_db, provider=provider
                    )
            except Exception as exc:
                logger.warning(f"[ShortTermMemory] Skipping rolling summary update: {exc}")

            try:
                await consolidate_turn_memories(
                    session_id=session_id,
                    agent_id=agent_id,
                    user_text=user_text,
                    assistant_text=assistant_content,
                    recorded_steps=trace_steps,
                    db=bg_db,
                    provider=provider,
                    message_count=message_count,
                )
            except Exception as exc:
                logger.warning(f"[LongTermMemory] Skipping turn memory consolidation: {exc}")
        finally:
            bg_db.close()


def _inject_spreadsheet_tool_if_needed(
    db: Session,
    session_id: str | None,
    attachment_ids: list[str] | None,
    agent_tools: list[Any],
) -> None:
    """Auto-enables `analyze_spreadsheet` when CSV or XLSX attachments exist in the turn or session.

    Args:
        db (Session): Active SQLAlchemy database session.
        session_id (str | None): Current conversation session UUID, if any.
        attachment_ids (list[str] | None): Attachment UUIDs attached to the current turn.
        agent_tools (list[Any]): Mutable list of resolved LangChain tools for this turn.
    """
    if any(getattr(t, "name", None) == "analyze_spreadsheet" for t in agent_tools):
        return

    has_spreadsheet = False
    if attachment_ids:
        rows = db.query(ChatAttachment.filename).filter(ChatAttachment.id.in_(attachment_ids)).all()
        has_spreadsheet = any(row[0].lower().endswith((".xlsx", ".csv")) for row in rows if row[0])

    if not has_spreadsheet and session_id:
        rows = (
            db.query(ChatAttachment.filename).filter(ChatAttachment.session_id == session_id).all()
        )
        has_spreadsheet = any(row[0].lower().endswith((".xlsx", ".csv")) for row in rows if row[0])

    if has_spreadsheet:
        tool = build_builtin_structured_tool("analyze_spreadsheet")
        if tool:
            agent_tools.append(tool)


def _latest_user_text(messages: list[ChatMessage]) -> str:
    """Returns the text of the latest user message of a request.

    Args:
        messages (list[ChatMessage]): Request messages.

    Returns:
        str: Latest user message text, empty when there is none.
    """
    return next((m.content for m in reversed(messages) if m.role == MessageRole.USER), "")


def _attach_files_to_last_user_message(
    db: Session,
    attachment_ids: list[str],
    full_messages: list[ChatMessage],
    dlp_active: bool = False,
    workspace_id: str | None = None,
    user_id: str | None = None,
) -> None:
    """Enriches the latest user ChatMessage with text files, images, and PDFs.

    Args:
        db (Session): Active SQLAlchemy database session.
        attachment_ids (list[str]): Ordered list of uploaded attachment UUIDs.
        full_messages (list[ChatMessage]): Prepared context messages sent to the LLM.
        dlp_active (bool, optional): Whether to apply DLP redaction to extracted text.
    """
    if not attachment_ids:
        return
    if len(attachment_ids) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise DomainError(
            message=f"Maximum {MAX_ATTACHMENTS_PER_MESSAGE} attachments allowed per message.",
            error_code="TOO_MANY_ATTACHMENTS",
            status_code=400,
        )

    att_query = db.query(ChatAttachment).filter(ChatAttachment.id.in_(attachment_ids))
    if workspace_id:
        att_query = att_query.filter(ChatAttachment.workspace_id == workspace_id)
    if user_id:
        att_query = att_query.filter(ChatAttachment.user_id == user_id)
    rows = att_query.all()
    by_id = {row.id: row for row in rows}
    ordered = [by_id[aid] for aid in attachment_ids if aid in by_id]
    if not ordered:
        return

    target_idx = next(
        (
            i
            for i in range(len(full_messages) - 1, -1, -1)
            if full_messages[i].role == MessageRole.USER
        ),
        None,
    )
    if target_idx is None:
        return

    target_msg = full_messages[target_idx]
    text_sections: list[str] = []
    multimodal_blocks: list[dict[str, Any]] = []

    for att in ordered:
        if att.is_image:
            data_uri = get_attachment_base64_data_uri(att)
            if data_uri:
                multimodal_blocks.append({"type": "image_url", "data_uri": data_uri})
        elif att.is_pdf:
            data_uri = get_attachment_base64_data_uri(att)
            base64_raw = data_uri.split(",", 1)[1] if data_uri and "," in data_uri else None
            multimodal_blocks.append(
                {
                    "type": "pdf",
                    "filename": att.filename,
                    "data_uri": data_uri,
                    "base64_data": base64_raw,
                    "fallback_text": format_attached_file_prompt(att, dlp_active=dlp_active),
                }
            )
        else:
            text_sections.append(format_attached_file_prompt(att, dlp_active=dlp_active))

    updated_content = target_msg.content
    if text_sections:
        joined = "\n\n".join(text_sections)
        updated_content = f"{updated_content}\n\n{joined}" if updated_content else joined

    full_messages[target_idx] = target_msg.model_copy(
        update={
            "content": updated_content,
            "content_blocks": multimodal_blocks or None,
        }
    )


async def _persist_chat_turn(
    db: Session,
    session_id: str,
    request_messages: list[ChatMessage],
    assistant_content: str,
    provider: ModelProvider,
    trace_steps: list[dict[str, Any]] | None = None,
    history_budget: int | None = None,
    agent_id: str | None = None,
    policy: AgentPolicyConfig | None = None,
    attachment_ids: list[str] | None = None,
) -> None:
    """Persists messages & working state synchronously, then schedules memory maintenance.

    Args:
        db (Session): Active SQLAlchemy database session.
        session_id (str): Target conversation session UUID string.
        request_messages (list[ChatMessage]): Incoming user messages for this turn.
        assistant_content (str): Final generated assistant response text.
        provider (ModelProvider): Active LLM provider used for summarization/consolidation.
        trace_steps (list[dict[str, Any]] | None, optional): Recorded reasoning/tool steps.
        history_budget (int | None, optional): Sentinel-computed history token budget.
        agent_id (str | None, optional): Active Agent UUID scoping long-term memories.
        policy (AgentPolicyConfig | None, optional): Active governance & DLP policy config.
    """
    dlp_active = bool(policy and policy.dlp_filter_active)
    clean_assistant = redact_sensitive_data(assistant_content) if dlp_active else assistant_content
    clean_steps = trace_steps
    if dlp_active and trace_steps:
        clean_steps = [
            {
                **step,
                "output": redact_sensitive_data(str(step["output"]))
                if step.get("output") is not None
                else None,
            }
            for step in trace_steps
        ]

    service = SessionService(db)
    last_user_msg_id: str | None = None
    for msg in request_messages:
        clean_content = redact_sensitive_data(msg.content) if dlp_active else msg.content
        saved_msg = service.add_message(session_id, msg.role, clean_content)
        if msg.role == MessageRole.USER:
            last_user_msg_id = saved_msg.id
    if attachment_ids and last_user_msg_id:
        (
            db.query(ChatAttachment)
            .filter(ChatAttachment.id.in_(attachment_ids))
            .update(
                {"session_id": session_id, "message_id": last_user_msg_id},
                synchronize_session=False,
            )
        )
        db.commit()
    service.add_message(
        session_id,
        "assistant",
        clean_assistant,
        trace_steps=clean_steps,
    )
    session = service.get_session(session_id)
    message_count = len(session.messages)
    if trace_steps:
        updated_state = extract_working_state_updates(
            trace_steps, existing_state=session.working_state
        )
        if updated_state != (session.working_state or {}):
            service.update_working_state(session_id, updated_state)

    latest_user_text = next(
        (m.content for m in reversed(request_messages) if m.role == MessageRole.USER),
        "",
    )
    # [Write-Behind] Offload LLM summarization and consolidation so SSE [DONE] fires immediately
    task = asyncio.create_task(
        _run_background_memory_maintenance(
            session_id=session_id,
            agent_id=agent_id,
            user_text=latest_user_text,
            assistant_content=assistant_content,
            trace_steps=trace_steps,
            provider=provider,
            history_budget=history_budget,
            message_count=message_count,
        )
    )
    _BACKGROUND_MEMORY_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_MEMORY_TASKS.discard)


def _resolve_provider_credentials(
    request: ChatRequest,
    db: Session,
    workspace_id: str | None = None,
) -> tuple[str | None, str | None, str | None, dict[str, str]]:
    """Resolves API key, base URL, system instruction, and custom gateway headers."""
    api_key = request.api_key
    base_url = request.base_url
    system_instruction = request.system_instruction
    custom_headers: dict[str, str] = {}

    # [Agent Override] If agent_id (or legacy assistant_id) provided, adopt agent's persona and model configuration
    target_agent_id = request.agent_id or request.assistant_id
    agent: Agent | None = None
    if target_agent_id:
        agent_q = db.query(Agent).filter(Agent.id == target_agent_id)
        if workspace_id:
            agent_q = agent_q.filter(Agent.workspace_id == workspace_id)
        agent = agent_q.first()
        if agent:
            if not system_instruction and agent.instructions:
                system_instruction = agent.instructions
            if not request.provider_name or request.provider_name == "openai":
                request.provider_name = agent.provider_id
            if not request.model_name:
                request.model_name = agent.model_name
            if not api_key and agent.api_key_encrypted:
                api_key = decrypt_api_key(agent.api_key_encrypted)
            if not base_url and agent.base_url:
                base_url = agent.base_url
    elif request.provider_name:
        # [Fallback to Provider Match] Check if an agent in this workspace matches the requested provider
        match_q = db.query(Agent).filter(Agent.provider_id == request.provider_name.lower().strip())
        if workspace_id:
            match_q = match_q.filter(Agent.workspace_id == workspace_id)
        matched_agent = match_q.first()
        if matched_agent:
            if not api_key and matched_agent.api_key_encrypted:
                api_key = decrypt_api_key(matched_agent.api_key_encrypted)
            if not base_url and matched_agent.base_url:
                base_url = matched_agent.base_url
            if not system_instruction and matched_agent.instructions:
                system_instruction = matched_agent.instructions

    if (
        workspace_id
        and request.provider_name
        and (not api_key or not base_url or not custom_headers)
    ):
        prov_cfg = _find_provider_config(db, workspace_id, request.provider_name, agent)
        if prov_cfg:
            if not api_key and prov_cfg.api_key_encrypted:
                api_key = decrypt_api_key(prov_cfg.api_key_encrypted)
            if not base_url and prov_cfg.base_url:
                base_url = prov_cfg.base_url
            if prov_cfg.custom_headers_encrypted:
                raw_hdrs = decrypt_api_key(prov_cfg.custom_headers_encrypted)
                if raw_hdrs:
                    try:
                        parsed_hdrs = json.loads(raw_hdrs)
                        if isinstance(parsed_hdrs, dict):
                            custom_headers = {
                                str(k): str(v) for k, v in parsed_hdrs.items() if str(k).strip()
                            }
                    except ValueError:
                        pass

    return api_key, base_url, system_instruction, custom_headers


def _resolve_target_agent(
    request: ChatRequest,
    db: Session,
    workspace_id: str | None = None,
) -> Agent | None:
    """Resolves the target Agent ORM entity for a chat request within the active workspace."""
    target_agent_id = request.agent_id or request.assistant_id
    if target_agent_id:
        q = db.query(Agent).filter(Agent.id == target_agent_id)
        if workspace_id:
            q = q.filter(Agent.workspace_id == workspace_id)
        return q.first()
    if request.provider_name:
        q = db.query(Agent).filter(Agent.provider_id == request.provider_name.lower().strip())
        if workspace_id:
            q = q.filter(Agent.workspace_id == workspace_id)
        return q.first()
    return None


def _resolve_runtime(payload: ChatRequest, db: Session, ctx: AuthContext) -> RuntimeAgent | None:
    """Resolves the configuration a chat turn runs: the agent's published version.

    A published version is authoritative: the model settings and prompt sent by the client
    (which mirror the editable draft) are replaced by the version's.

    Args:
        payload (ChatRequest): Chat request, updated in place for published versions.
        db (Session): Database session.
        ctx (AuthContext): Caller context.

    Returns:
        RuntimeAgent | None: Resolved agent, or None for a chat without agent.

    Raises:
        DomainError: 409 when the agent has no published version yet.
    """
    agent = _resolve_target_agent(payload, db, workspace_id=ctx.workspace_id)
    if agent is not None and not can_view_agent(db, agent, ctx):
        # [Legacy Fallback] A chat without agent id may match an agent by provider: never one
        # the caller cannot see
        if not (payload.agent_id or payload.assistant_id):
            return None
        # [Sharing] Private agents answer only the people they are shared with, even when
        # their id is known
        raise DomainError(message="Agent not found.", error_code="AGENT_NOT_FOUND", status_code=404)
    if agent is None:
        return None
    # [Release Gate] Chat only serves published versions; drafts are tested with evaluations
    if agent.active_version_id is None:
        raise DomainError(
            message=f"'{agent.name}' is not published yet. Publish a version before chatting with it.",
            error_code="AGENT_NOT_PUBLISHED",
            status_code=status.HTTP_409_CONFLICT,
        )
    runtime = resolve_runtime_agent(db, agent)
    if runtime.version_id is not None:
        frozen = runtime.agent
        payload.provider_name = frozen.provider_id
        payload.model_name = frozen.model_name
        payload.temperature = frozen.temperature
        payload.max_tokens = frozen.max_tokens
        payload.enable_reasoning = frozen.enable_reasoning
        payload.reasoning_effort = cast(
            Literal["low", "medium", "high"],
            frozen.reasoning_effort
            if frozen.reasoning_effort in ("low", "medium", "high")
            else "medium",
        )
        payload.system_instruction = frozen.instructions
    return runtime


_STOPPED_NOTES = {
    "cancelled": "Stopped by the user.",
    "timed_out": "Stopped at the run time limit.",
    "failed": "Stopped by an error.",
}


def _run_limits_of(agent: Agent | None) -> AgentRunLimits:
    """Reads the run budget of an agent, with platform defaults.

    Args:
        agent (Agent | None): Executing agent.

    Returns:
        AgentRunLimits: Steps, tokens and time allowed for one run.
    """
    raw = agent.run_limits if agent is not None and isinstance(agent.run_limits, dict) else {}
    return AgentRunLimits.model_validate(raw)


def _build_turn_telemetry_context(
    ctx: AuthContext,
    target_agent: Agent | None,
    session_id: str | None,
    db: Session,
    provider_name: str,
    agent_version_id: str | None = None,
) -> TelemetryContext:
    """Builds the tenant and provider telemetry context for a chat turn.

    Args:
        ctx (AuthContext): Authenticated request context providing workspace and user.
        target_agent (Agent | None): Resolved agent executing the turn, if any.
        session_id (str | None): Persisted conversation session UUID, if any.
        db (Session): Database session used to resolve the provider configuration.
        provider_name (str): Provider adapter identifier the turn runs on.
        agent_version_id (str | None, optional): Published version executing the turn; None
            for a draft. Defaults to None.

    Returns:
        TelemetryContext: Context without OpenTelemetry parent; set by the turn span.
    """
    provider_cfg = _find_provider_config(db, ctx.workspace_id, provider_name, target_agent)
    return TelemetryContext(
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
        agent_id=target_agent.id if target_agent else None,
        agent_version_id=agent_version_id,
        session_id=session_id,
        kind="chat",
        provider_config_id=provider_cfg.id if provider_cfg else None,
        provider_name=provider_display_name(provider_cfg) if provider_cfg else provider_name,
    )


class ApprovalDecisionRequest(BaseModel):
    """Operator decision payload for resolving a paused Human-in-the-Loop tool call."""

    decision: Literal["approve", "reject"]


@router.post("/approvals/{approval_id}", status_code=status.HTTP_200_OK)
async def resolve_tool_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    """Resolves a pending Human-in-the-Loop tool approval request."""
    resolved = approval_manager.resolve(
        approval_id, payload.decision, workspace_id=ctx.workspace_id, user_id=ctx.user_id
    )
    if not resolved:
        raise DomainError(
            message=f"Approval request '{approval_id}' not found or already expired.",
            error_code="APPROVAL_NOT_FOUND",
            status_code=404,
        )
    approval = db.get(ToolApproval, approval_id)
    record_audit_event(
        db=db,
        action=f"hitl.{payload.decision}",
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user_id,
        resource_type="tool_approval",
        resource_id=approval_id,
        # [Audit] The tool name says what was allowed; arguments may hold personal data
        metadata={"tool": approval.tool_name} if approval is not None else None,
        commit=True,
    )
    return {"approval_id": approval_id, "decision": payload.decision}


@router.post("", response_model=ChatResponse, status_code=status.HTTP_200_OK)
@limiter.limit("30/minute", key_func=get_rate_limit_key)
async def generate_chat(
    request: Request,
    response: Response,
    payload: ChatRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))],
    db: Annotated[Session, Depends(get_db)],
) -> ChatResponse:
    """Synchronous chat endpoint generating a complete response."""
    # [Versioning] Resolved first: a published version overrides the client's model settings
    runtime = _resolve_runtime(payload, db, ctx)
    target_agent = runtime.agent if runtime else None
    version_id = runtime.version_id if runtime else None
    resolved_api_key, resolved_base_url, resolved_system_prompt, resolved_headers = (
        _resolve_provider_credentials(payload, db, workspace_id=ctx.workspace_id)
    )
    # [Skills] Only names and descriptions enter the prompt; full instructions load on demand
    agent_skills = runtime.skills if runtime else []
    base_system_prompt = resolved_system_prompt
    resolved_system_prompt = with_skills_catalog(resolved_system_prompt, agent_skills)
    prompt_with_skills = resolved_system_prompt
    # [Sub-agents] Only names and descriptions enter the prompt; tasks run on delegation
    agent_subagents = runtime.subagents if runtime else []
    resolved_system_prompt = with_subagents_catalog(resolved_system_prompt, agent_subagents)
    resolved_enable_reasoning = (
        payload.enable_reasoning
        if payload.enable_reasoning is not None
        else (target_agent.enable_reasoning if target_agent else False)
    )
    raw_effort = payload.reasoning_effort or (
        target_agent.reasoning_effort if target_agent else "medium"
    )
    resolved_reasoning_effort = cast(
        Literal["low", "medium", "high"],
        raw_effort if raw_effort in ("low", "medium", "high") else "medium",
    )
    provider = _get_provider(
        payload.provider_name,
        payload.model_name,
        api_key=resolved_api_key,
        base_url=resolved_base_url,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        system_instruction=resolved_system_prompt,
        enable_reasoning=resolved_enable_reasoning,
        reasoning_effort=resolved_reasoning_effort,
        default_headers=resolved_headers,
    )
    agent_policy = parse_agent_policies(target_agent.policies if target_agent else None)
    # [MCP Sessions] One connection per server for the whole turn, opened on first use
    run_sessions = McpRunSessions()
    with use_mcp_sessions(run_sessions):
        agent_tools = await build_langchain_tools_for_agent(target_agent, db)
    # [RAG] Agents with indexed documents get a tenant-scoped knowledge search tool
    agent_tools.extend(build_knowledge_tools(db, target_agent))
    agent_tools.extend(build_skill_tools(agent_skills))
    delegate_tool = build_delegate_tool(
        agent_subagents,
        ctx.workspace_id,
        versions=runtime.subagent_versions if runtime else None,
        use_draft=runtime.use_draft if runtime else False,
    )
    if delegate_tool is not None:
        agent_tools.append(delegate_tool)
    if agent_tools:
        # [Planning] Agents with tools can keep a visible task list for multi-step work
        agent_tools.append(build_task_list_tool())
    _inject_spreadsheet_tool_if_needed(db, payload.session_id, payload.attachment_ids, agent_tools)
    retrieved_memories: list[Any] = []
    full_messages, target_session_id, history_budget = _prepare_messages_context(
        payload.messages,
        payload.session_id,
        db,
        model_name=payload.model_name,
        provider_id=payload.provider_name,
        system_prompt=resolved_system_prompt,
        tools=agent_tools,
        max_output_tokens=payload.max_tokens,
        agent_id=target_agent.id if target_agent else None,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
        memory_sink=retrieved_memories,
    )
    _attach_files_to_last_user_message(
        db,
        payload.attachment_ids,
        full_messages,
        dlp_active=agent_policy.dlp_filter_active,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
    )
    # [Context Panel] What this turn sends, part by part, for the conversation's Context tab
    record_context_snapshot(
        db,
        target_session_id,
        base_prompt=base_system_prompt,
        prompt_with_skills=prompt_with_skills,
        system_prompt=resolved_system_prompt,
        tools=agent_tools,
        full_messages=full_messages,
        request_count=len(payload.messages),
        memories=retrieved_memories,
        history_budget=history_budget,
        max_output_tokens=payload.max_tokens,
        model_name=payload.model_name,
        chat_model=getattr(provider, "chat_model", None),
        provider_id=payload.provider_name,
    )

    # [Tracing] Root span of the turn; LLM and tool spans attach to it via the telemetry context
    base_telemetry = _build_turn_telemetry_context(
        ctx, target_agent, target_session_id, db, payload.provider_name, version_id
    )
    turn_span, turn_parent = start_turn_span(
        base_telemetry,
        target_agent.name if target_agent else None,
        _latest_user_text(payload.messages),
    )
    set_telemetry_context(replace(base_telemetry, otel_parent=turn_parent))
    turn_error: BaseException | None = None
    try:
        if agent_tools and isinstance(provider, LangChainModelProvider):
            lc_messages = provider._format_messages(full_messages, resolved_system_prompt)
            collected_parts: list[str] = []
            recorded_steps: list[dict[str, Any]] = []
            with use_mcp_sessions(run_sessions):
                sync_limits = _run_limits_of(target_agent)
                async for evt in run_agent_tool_loop(
                    provider.chat_model,
                    lc_messages,
                    agent_tools,
                    max_iterations=sync_limits.max_steps,
                    policy=agent_policy,
                    allow_hitl=False,
                    token_budget=sync_limits.max_tokens,
                ):
                    evt_type = evt.get("type")
                    if evt_type == "token":
                        collected_parts.append(str(evt.get("delta_content", "")))
                    elif evt_type in ("think", "think_delta"):
                        if resolved_enable_reasoning:
                            record_trace_event(recorded_steps, evt)
                    else:
                        record_trace_event(recorded_steps, evt)
            final_text = "".join(collected_parts)
            set_turn_io(turn_span, answer=final_text)
            if target_session_id:
                await _persist_chat_turn(
                    db=db,
                    session_id=target_session_id,
                    request_messages=payload.messages,
                    assistant_content=final_text,
                    provider=provider,
                    trace_steps=recorded_steps or None,
                    history_budget=history_budget,
                    agent_id=target_agent.id if target_agent else None,
                    policy=agent_policy,
                    attachment_ids=payload.attachment_ids,
                )
            return ChatResponse(
                content=final_text,
                provider_name=payload.provider_name,
                model_name=payload.model_name,
                usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                finish_reason="stop",
                session_id=target_session_id,
            )

        model_response: ModelResponse = await provider.generate(
            messages=full_messages,
            temperature=payload.temperature,
            max_tokens=payload.max_tokens,
            system_instruction=resolved_system_prompt,
        )

        set_turn_io(turn_span, answer=model_response.content)
        # [Persistence] If session_id provided, store user prompt and assistant response
        if target_session_id:
            await _persist_chat_turn(
                db=db,
                session_id=target_session_id,
                request_messages=payload.messages,
                assistant_content=model_response.content,
                provider=provider,
                history_budget=history_budget,
                agent_id=target_agent.id if target_agent else None,
                policy=agent_policy,
                attachment_ids=payload.attachment_ids,
            )

        return ChatResponse(
            content=model_response.content,
            provider_name=payload.provider_name,
            model_name=model_response.model_name,
            usage={
                "prompt_tokens": model_response.usage.prompt_tokens,
                "completion_tokens": model_response.usage.completion_tokens,
                "total_tokens": model_response.usage.total_tokens,
            },
            finish_reason=model_response.finish_reason,
            session_id=target_session_id,
        )

    except BaseException as exc:
        turn_error = exc
        raise
    finally:
        await run_sessions.aclose()
        end_span(turn_span, turn_error)


@router.post("/stream", status_code=status.HTTP_200_OK)
@limiter.limit("30/minute", key_func=get_rate_limit_key)
async def stream_chat(
    request: Request,
    payload: ChatRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CHAT_RUN.value))],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    """Streaming chat endpoint serving real-time Server-Sent Events (SSE)."""
    # [Versioning] Resolved first: a published version overrides the client's model settings
    runtime = _resolve_runtime(payload, db, ctx)
    target_agent = runtime.agent if runtime else None
    version_id = runtime.version_id if runtime else None
    resolved_api_key, resolved_base_url, resolved_system_prompt, resolved_headers = (
        _resolve_provider_credentials(payload, db, workspace_id=ctx.workspace_id)
    )
    # [Skills] Only names and descriptions enter the prompt; full instructions load on demand
    agent_skills = runtime.skills if runtime else []
    base_system_prompt = resolved_system_prompt
    resolved_system_prompt = with_skills_catalog(resolved_system_prompt, agent_skills)
    prompt_with_skills = resolved_system_prompt
    # [Sub-agents] Only names and descriptions enter the prompt; tasks run on delegation
    agent_subagents = runtime.subagents if runtime else []
    resolved_system_prompt = with_subagents_catalog(resolved_system_prompt, agent_subagents)
    resolved_enable_reasoning = (
        payload.enable_reasoning
        if payload.enable_reasoning is not None
        else (target_agent.enable_reasoning if target_agent else False)
    )
    raw_effort = payload.reasoning_effort or (
        target_agent.reasoning_effort if target_agent else "medium"
    )
    resolved_reasoning_effort = cast(
        Literal["low", "medium", "high"],
        raw_effort if raw_effort in ("low", "medium", "high") else "medium",
    )
    provider = _get_provider(
        payload.provider_name,
        payload.model_name,
        api_key=resolved_api_key,
        base_url=resolved_base_url,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        system_instruction=resolved_system_prompt,
        enable_reasoning=resolved_enable_reasoning,
        reasoning_effort=resolved_reasoning_effort,
        default_headers=resolved_headers,
    )
    agent_policy = parse_agent_policies(target_agent.policies if target_agent else None)
    # [MCP Sessions] One connection per server for the whole turn, opened on first use
    run_sessions = McpRunSessions()
    with use_mcp_sessions(run_sessions):
        agent_tools = await build_langchain_tools_for_agent(target_agent, db)
    # [RAG] Agents with indexed documents get a tenant-scoped knowledge search tool
    agent_tools.extend(build_knowledge_tools(db, target_agent))
    agent_tools.extend(build_skill_tools(agent_skills))
    delegate_tool = build_delegate_tool(
        agent_subagents,
        ctx.workspace_id,
        versions=runtime.subagent_versions if runtime else None,
        use_draft=runtime.use_draft if runtime else False,
    )
    if delegate_tool is not None:
        agent_tools.append(delegate_tool)
    if agent_tools:
        # [Planning] Agents with tools can keep a visible task list for multi-step work
        agent_tools.append(build_task_list_tool())
    _inject_spreadsheet_tool_if_needed(db, payload.session_id, payload.attachment_ids, agent_tools)
    retrieved_memories: list[Any] = []
    full_messages, target_session_id, history_budget = _prepare_messages_context(
        payload.messages,
        payload.session_id,
        db,
        model_name=payload.model_name,
        provider_id=payload.provider_name,
        system_prompt=resolved_system_prompt,
        tools=agent_tools,
        max_output_tokens=payload.max_tokens,
        agent_id=target_agent.id if target_agent else None,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
        memory_sink=retrieved_memories,
    )
    _attach_files_to_last_user_message(
        db,
        payload.attachment_ids,
        full_messages,
        dlp_active=agent_policy.dlp_filter_active,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
    )
    # [Context Panel] What this turn sends, part by part, for the conversation's Context tab
    record_context_snapshot(
        db,
        target_session_id,
        base_prompt=base_system_prompt,
        prompt_with_skills=prompt_with_skills,
        system_prompt=resolved_system_prompt,
        tools=agent_tools,
        full_messages=full_messages,
        request_count=len(payload.messages),
        memories=retrieved_memories,
        history_budget=history_budget,
        max_output_tokens=payload.max_tokens,
        model_name=payload.model_name,
        chat_model=getattr(provider, "chat_model", None),
        provider_id=payload.provider_name,
    )

    # [Session Scope] Resolved before the run starts: the request DB session closes with it
    base_telemetry = _build_turn_telemetry_context(
        ctx, target_agent, target_session_id, db, payload.provider_name, version_id
    )
    run_limits = _run_limits_of(target_agent)
    agent_id = target_agent.id if target_agent else None
    agent_name = target_agent.name if target_agent else None

    async def produce_events(state: TurnState) -> AsyncGenerator[dict[str, Any], None]:
        """Produces the client events of the turn, recording its answer and trace.

        Args:
            state (TurnState): Filled with the answer text and trace steps as they come.

        Yields:
            dict[str, Any]: Client events (``tool_event`` or ``delta_content``).
        """
        # [Reattach] A client replaying the run sees the question; it is saved at the end
        yield {
            "turn": {
                "user": next(
                    (m.content for m in reversed(payload.messages) if m.role == MessageRole.USER),
                    "",
                )
            }
        }
        logger.info(
            f"[Stream] Starting run for provider='{payload.provider_name}', model='{payload.model_name}'"
        )
        # [Tracing] Set inside the run task, which outlives the request
        turn_span, turn_parent = start_turn_span(
            base_telemetry, agent_name, _latest_user_text(payload.messages)
        )
        set_telemetry_context(replace(base_telemetry, otel_parent=turn_parent))
        turn_error: BaseException | None = None
        try:
            if agent_tools and isinstance(provider, LangChainModelProvider):
                lc_messages = provider._format_messages(full_messages, resolved_system_prompt)
                with use_mcp_sessions(run_sessions):
                    async for evt in run_agent_tool_loop(
                        provider.chat_model,
                        lc_messages,
                        agent_tools,
                        max_iterations=run_limits.max_steps,
                        policy=agent_policy,
                        allow_hitl=True,
                        token_budget=run_limits.max_tokens,
                    ):
                        evt_type = evt.get("type")
                        if evt_type in (
                            "tool_start",
                            "tool_end",
                            "approval_required",
                            "subagent_event",
                            "tool_preparing",
                        ):
                            # [Live Only] Tool calls being written are shown, not saved
                            if evt_type not in ("approval_required", "tool_preparing"):
                                record_trace_event(state.steps, evt)
                            yield {"tool_event": evt}
                        elif evt_type in ("think", "think_delta"):
                            # [Config Gate] Only capture and stream reasoning when enabled in assistant config
                            if resolved_enable_reasoning:
                                record_trace_event(state.steps, evt)
                                yield {"tool_event": evt}
                        elif evt_type == "token":
                            delta = str(evt.get("delta_content", ""))
                            state.content += delta
                            yield {"delta_content": delta, "finish_reason": "stop"}
            else:
                async for chunk in provider.stream(
                    messages=full_messages,
                    temperature=payload.temperature,
                    max_tokens=payload.max_tokens,
                    system_instruction=resolved_system_prompt,
                ):
                    if chunk.delta_reasoning and resolved_enable_reasoning:
                        think_evt: dict[str, Any] = {
                            "type": "think_delta",
                            "delta": chunk.delta_reasoning,
                        }
                        record_trace_event(state.steps, think_evt)
                        yield {"tool_event": think_evt}
                    if chunk.delta_content:
                        state.content += chunk.delta_content
                        yield {
                            "delta_content": chunk.delta_content,
                            "finish_reason": chunk.finish_reason,
                        }
            logger.info(f"[Stream] Run completed. Generated length={len(state.content)}")
        except BaseException as exc:
            turn_error = exc
            raise
        finally:
            # [Cleanup] Runs on stop and timeout too: closes the span and the turn's sandboxes
            await run_sessions.aclose()
            set_turn_io(turn_span, answer=state.content)
            end_span(turn_span, turn_error)

    async def finish_turn(state: TurnState, status: str) -> None:
        """Saves the turn in the conversation, partial answers included.

        Args:
            state (TurnState): What the run produced.
            status (str): Final run status.
        """
        if not target_session_id or not (state.content or state.steps):
            return
        content = state.content
        if status != "completed":
            # [Partial Results] The saved answer says it was cut short
            content = f"{content}\n\n_({_STOPPED_NOTES.get(status, 'Stopped early.')})_".strip()
        db_session = SessionLocal()
        try:
            await _persist_chat_turn(
                db=db_session,
                session_id=target_session_id,
                request_messages=payload.messages,
                assistant_content=content,
                provider=provider,
                trace_steps=state.steps or None,
                history_budget=history_budget,
                agent_id=agent_id,
                policy=agent_policy,
                attachment_ids=payload.attachment_ids,
            )
        finally:
            db_session.close()

    # [Durable Run] The turn runs in the background: closing this stream never stops it
    run_id = start_run(
        workspace_id=ctx.workspace_id,
        user_id=ctx.user_id,
        session_id=target_session_id,
        agent_id=agent_id,
        agent_version_id=version_id,
        produce=produce_events,
        finish=finish_turn,
        timeout_seconds=run_limits.timeout_seconds,
    )
    return StreamingResponse(
        stream_run(run_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
