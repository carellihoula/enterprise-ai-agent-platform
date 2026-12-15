"""LangChain callback handler recording every LLM call for usage accounting and tracing.

The handler is attached once to each ``BaseChatModel`` instance, so it observes direct
``ainvoke``/``astream`` calls, the tool-calling loop (``bind_tools`` keeps the model's
callbacks), and background memory maintenance alike. For each call it:

1. opens an OpenTelemetry span parented to the current chat turn, and
2. writes one ``LlmCall`` row (tokens, frozen cost, latency, TTFT) to Postgres.

Both outputs come from the same normalized numbers, so the in-app dashboard and external
tools such as Langfuse can never disagree on token counts.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, GenerationChunk, LLMResult
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from app.core.database import SessionLocal
from app.core.observability import get_tracer
from app.models.observability import LlmCall
from app.services.observability.context import TelemetryContext, get_telemetry_context
from app.services.observability.pricing import (
    PriceRates,
    UsageCounts,
    compute_cost_usd,
    resolve_rates,
)
from app.services.observability.tracing import (
    ATTR_INPUT_MESSAGES,
    ATTR_OPENINFERENCE_KIND,
    ATTR_OUTPUT_MESSAGES,
    ATTR_SPAN_KIND,
    content_export_enabled,
    error_description,
    format_span_ids,
    messages_attribute,
    set_content,
    tenant_attributes,
)

logger = logging.getLogger(__name__)

# [Estimation] Common heuristic of ~4 characters per token for providers omitting usage
_CHARS_PER_TOKEN = 4


@dataclass
class _CallState:
    """Mutable per-run bookkeeping between start and end callbacks.

    Args:
        ctx (TelemetryContext): Telemetry context captured when the call started.
        span (Span): OpenTelemetry span of the call.
        started_at (datetime): Wall-clock start timestamp.
        started_perf (float): Monotonic start time used for latency measurement.
        estimated_input_tokens (int): Character-based prompt estimate used as fallback.
        first_token_perf (float | None): Monotonic time of the first streamed token.
        streamed_chars (int): Characters streamed so far, used for cancelled calls.
    """

    ctx: TelemetryContext
    span: Span
    started_at: datetime
    started_perf: float
    estimated_input_tokens: int
    first_token_perf: float | None = None
    streamed_chars: int = 0


@dataclass(frozen=True)
class NormalizedUsage:
    """Token counts extracted from a provider response.

    Args:
        counts (UsageCounts): Token counts used for pricing.
        reasoning_tokens (int): Reasoning tokens included in output tokens.
        estimated (bool): True when counts are character-based estimates.
    """

    counts: UsageCounts
    reasoning_tokens: int
    estimated: bool


def _response_messages(response: LLMResult | None) -> list[Any]:
    """Collects the messages a model returned, for content export.

    Args:
        response (LLMResult | None): Result passed to ``on_llm_end``, None on errors.

    Returns:
        list[Any]: LangChain messages of the first generation batch.
    """
    if response is None or not response.generations:
        return []
    # [Typing] Only chat generations carry a message; plain text completions are skipped
    return [g.message for g in response.generations[0] if isinstance(g, ChatGeneration)]


# [Request Params] Sampling settings the export tools show next to a generation
_REQUEST_PARAMS = {
    "temperature": "gen_ai.request.temperature",
    "max_tokens": "gen_ai.request.max_tokens",
    "max_output_tokens": "gen_ai.request.max_tokens",
    "top_p": "gen_ai.request.top_p",
    "top_k": "gen_ai.request.top_k",
    "seed": "gen_ai.request.seed",
}


def _request_attributes(invocation_params: Any) -> dict[str, Any]:
    """Maps the model's request settings to GenAI and OpenInference attributes.

    Args:
        invocation_params (Any): ``invocation_params`` LangChain passes to the callback.

    Returns:
        dict[str, Any]: Request attributes; empty when the provider reports none.
    """
    if not isinstance(invocation_params, dict):
        return {}
    picked = {
        name: value
        for name, value in invocation_params.items()
        if name in _REQUEST_PARAMS
        and isinstance(value, int | float)
        and not isinstance(value, bool)
    }
    attrs: dict[str, Any] = {_REQUEST_PARAMS[name]: value for name, value in picked.items()}
    if picked:
        attrs["llm.invocation_parameters"] = json.dumps(picked)
    return attrs


def _finish_reasons(response: LLMResult | None) -> list[str]:
    """Reads why the model stopped (``stop``, ``length``, ``tool_calls``...).

    Args:
        response (LLMResult | None): Final model result.

    Returns:
        list[str]: One reason per generation that reports it.
    """
    if response is None or not response.generations:
        return []
    reasons: list[str] = []
    for generation in response.generations[0]:
        info = generation.generation_info or {}
        metadata = getattr(getattr(generation, "message", None), "response_metadata", None) or {}
        reason = (
            info.get("finish_reason")
            or metadata.get("finish_reason")
            or metadata.get("stop_reason")
        )
        if reason:
            # [Enums] Some SDKs return enum members; the export needs the plain name
            reasons.append(str(getattr(reason, "name", reason)).lower())
    return reasons


def _content_chars(content: Any) -> int:
    """Counts textual characters in a LangChain message content payload.

    Args:
        content (Any): String or list of content blocks.

    Returns:
        int: Approximate number of characters.
    """
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        total = 0
        for block in content:
            if isinstance(block, str):
                total += len(block)
            elif isinstance(block, dict):
                total += len(str(block.get("text") or block.get("thinking") or ""))
        return total
    return 0


def extract_usage(
    response: LLMResult | None, fallback_input: int, fallback_output_chars: int
) -> NormalizedUsage:
    """Normalizes token usage from a LangChain result across providers.

    Args:
        response (LLMResult | None): Result passed to ``on_llm_end``/``on_llm_error``.
        fallback_input (int): Estimated prompt tokens if the provider reports none.
        fallback_output_chars (int): Streamed characters if no generation text is available.

    Returns:
        NormalizedUsage: Token counts, flagged as estimated when usage was missing.
    """
    message: Any = None
    output_chars = fallback_output_chars
    if response is not None and response.generations and response.generations[0]:
        generation = response.generations[0][0]
        message = getattr(generation, "message", None)
        output_chars = max(output_chars, len(getattr(generation, "text", "") or ""))

    meta = getattr(message, "usage_metadata", None) or {}
    if meta.get("input_tokens") or meta.get("output_tokens"):
        input_details = meta.get("input_token_details") or {}
        output_details = meta.get("output_token_details") or {}
        return NormalizedUsage(
            counts=UsageCounts(
                input_tokens=int(meta.get("input_tokens") or 0),
                output_tokens=int(meta.get("output_tokens") or 0),
                cached_input_tokens=int(input_details.get("cache_read") or 0),
                cache_write_tokens=int(input_details.get("cache_creation") or 0),
            ),
            reasoning_tokens=int(output_details.get("reasoning") or 0),
            estimated=False,
        )

    # [Legacy Providers] Some integrations only expose OpenAI-style token_usage in llm_output
    legacy = (response.llm_output or {}) if response is not None else {}
    token_usage = legacy.get("token_usage") or legacy.get("usage") or {}
    prompt = int(token_usage.get("prompt_tokens") or token_usage.get("input_tokens") or 0)
    completion = int(token_usage.get("completion_tokens") or token_usage.get("output_tokens") or 0)
    if prompt or completion:
        return NormalizedUsage(
            counts=UsageCounts(input_tokens=prompt, output_tokens=completion),
            reasoning_tokens=0,
            estimated=False,
        )

    return NormalizedUsage(
        counts=UsageCounts(
            input_tokens=fallback_input,
            output_tokens=output_chars // _CHARS_PER_TOKEN,
        ),
        reasoning_tokens=0,
        estimated=True,
    )


def _lookup_rates(
    workspace_id: str, provider_id: str, provider_config_id: str | None, model: str
) -> PriceRates | None:
    """Resolves the workspace price for a call with a dedicated session, never raising.

    Args:
        workspace_id (str): Workspace that made the call.
        provider_id (str): Provider adapter identifier used for the call.
        provider_config_id (str | None): Provider configuration used, if any.
        model (str): Model identifier used for the call.

    Returns:
        PriceRates | None: Rates, or None when unpriced or when the lookup failed.
    """
    db = SessionLocal()
    try:
        return resolve_rates(db, workspace_id, provider_id, provider_config_id, model)
    except Exception as exc:
        # [Resilience] A pricing failure leaves the call unpriced; it can be backfilled later
        logger.error("[Usage] Failed to resolve model price: %s", exc)
        return None
    finally:
        db.close()


def _persist_call(row: LlmCall) -> None:
    """Writes an ``LlmCall`` row with a dedicated session, never raising.

    Args:
        row (LlmCall): Fully populated usage row.
    """
    db = SessionLocal()
    try:
        db.add(row)
        db.commit()
    except Exception as exc:
        db.rollback()
        # [Resilience] Accounting failures are logged loudly but never break the chat turn
        logger.error("[Usage] Failed to persist LLM call usage: %s", exc)
    finally:
        db.close()


class UsageRecorderCallback(AsyncCallbackHandler):
    """Records usage rows and LLM spans for every chat model invocation.

    Args:
        provider_id (str): Provider identifier configured for the model.
        model_name (str): Model identifier configured for the model.
    """

    def __init__(self, provider_id: str, model_name: str) -> None:
        self.provider_id = provider_id
        self.model_name = model_name or "unknown"
        self._runs: dict[UUID, _CallState] = {}

    async def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Opens the LLM span and starts latency measurement.

        Args:
            serialized (dict[str, Any]): Serialized model description (unused).
            messages (list[list[BaseMessage]]): Prompt batches sent to the model.
            run_id (UUID): LangChain run identifier correlating callbacks.
            **kwargs (Any): Additional LangChain callback metadata.
        """
        ctx = get_telemetry_context()
        if ctx is None:
            return
        prompt_chars = sum(_content_chars(m.content) for batch in messages for m in batch)
        span = get_tracer().start_span(
            f"chat {self.model_name}",
            context=ctx.otel_parent,
            kind=SpanKind.CLIENT,
            attributes={
                **tenant_attributes(ctx),
                ATTR_SPAN_KIND: "llm",
                "platform.call_kind": ctx.kind,
                "gen_ai.operation.name": "chat",
                "gen_ai.provider.name": self.provider_id,
                "gen_ai.request.model": self.model_name,
                ATTR_OPENINFERENCE_KIND: "LLM",
                "llm.model_name": self.model_name,
                "llm.provider": self.provider_id,
                **_request_attributes(kwargs.get("invocation_params")),
                # [Background Calls] A call outside any turn is its own trace: name it after
                # its purpose (memory maintenance, connection test...) instead of the model
                **(
                    {"langfuse.trace.name": ctx.kind, "langfuse.trace.tags": [ctx.kind]}
                    if ctx.otel_parent is None
                    else {}
                ),
            },
        )
        if content_export_enabled() and span.is_recording() and messages:
            set_content(span, ATTR_INPUT_MESSAGES, messages_attribute(messages[0]))
        self._runs[run_id] = _CallState(
            ctx=ctx,
            span=span,
            started_at=datetime.now(UTC),
            started_perf=time.perf_counter(),
            estimated_input_tokens=prompt_chars // _CHARS_PER_TOKEN,
        )

    async def on_llm_new_token(
        self,
        token: str | list[str | dict[str, Any]],
        *,
        chunk: GenerationChunk | ChatGenerationChunk | None = None,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        """Captures time to first output (text, reasoning, or tool call) and streamed volume.

        Args:
            token (str | list[str | dict[str, Any]]): Streamed text delta or content blocks.
            chunk (GenerationChunk | ChatGenerationChunk | None, optional): Raw streamed chunk.
            run_id (UUID): LangChain run identifier.
            **kwargs (Any): Additional callback metadata.
        """
        state = self._runs.get(run_id)
        if state is None:
            return
        message = getattr(chunk, "message", None)
        chunk_chars = _content_chars(getattr(message, "content", None))
        delta_chars = max(_content_chars(token), chunk_chars)
        # [Tool Steps] Agent-loop steps often answer with a tool call only; its streamed
        # name/arguments are the first output, so they count for TTFT and output volume
        tool_chars = sum(
            len(str(tc.get("name") or "")) + len(str(tc.get("args") or ""))
            for tc in (getattr(message, "tool_call_chunks", None) or [])
        )
        # [TTFT] Ignore empty metadata-only chunks some providers send before content
        if (delta_chars or tool_chars) and state.first_token_perf is None:
            state.first_token_perf = time.perf_counter()
        state.streamed_chars += delta_chars + tool_chars

    async def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        """Finalizes a successful call: span attributes and usage row.

        Args:
            response (LLMResult): Aggregated model result including usage metadata.
            run_id (UUID): LangChain run identifier.
            **kwargs (Any): Additional callback metadata.
        """
        state = self._runs.pop(run_id, None)
        if state is None:
            return
        rates = await asyncio.to_thread(
            _lookup_rates,
            state.ctx.workspace_id,
            self.provider_id,
            state.ctx.provider_config_id,
            self.model_name,
        )
        row = self._finalize(state, response, status="ok", error=None, rates=rates)
        await asyncio.to_thread(_persist_call, row)

    async def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        """Finalizes a failed or cancelled call.

        Cancelled streams were still partially billed by the provider, so their partial
        output is recorded as an estimate instead of being dropped.

        Args:
            error (BaseException): Raised exception (``CancelledError`` on client disconnect).
            run_id (UUID): LangChain run identifier.
            **kwargs (Any): Additional callback metadata, possibly a partial ``response``.
        """
        state = self._runs.pop(run_id, None)
        if state is None:
            return
        cancelled = isinstance(error, asyncio.CancelledError)
        partial = kwargs.get("response")
        if cancelled:
            # [Cancellation] The task is being torn down; avoid any further await point
            rates = _lookup_rates(
                state.ctx.workspace_id,
                self.provider_id,
                state.ctx.provider_config_id,
                self.model_name,
            )
        else:
            rates = await asyncio.to_thread(
                _lookup_rates,
                state.ctx.workspace_id,
                self.provider_id,
                state.ctx.provider_config_id,
                self.model_name,
            )
        row = self._finalize(
            state,
            partial if isinstance(partial, LLMResult) else None,
            status="cancelled" if cancelled else "error",
            error=error,
            rates=rates,
        )
        if cancelled:
            _persist_call(row)
        else:
            await asyncio.to_thread(_persist_call, row)

    def _finalize(
        self,
        state: _CallState,
        response: LLMResult | None,
        status: str,
        error: BaseException | None,
        rates: PriceRates | None,
    ) -> LlmCall:
        """Ends the span and builds the usage row from the same normalized numbers.

        Args:
            state (_CallState): Bookkeeping captured at call start.
            response (LLMResult | None): Final or partial model result.
            status (str): ``ok``, ``error`` or ``cancelled``.
            error (BaseException | None): Failure cause, if any.
            rates (PriceRates | None): Workspace price of the model, None when unpriced.

        Returns:
            LlmCall: Unsaved ORM row ready for persistence.
        """
        now_perf = time.perf_counter()
        latency_ms = int((now_perf - state.started_perf) * 1000)
        ttft_ms = (
            int((state.first_token_perf - state.started_perf) * 1000)
            if state.first_token_perf is not None
            else None
        )
        if status == "error":
            usage = NormalizedUsage(UsageCounts(0, 0), 0, estimated=False)
        else:
            usage = extract_usage(response, state.estimated_input_tokens, state.streamed_chars)
        cost = compute_cost_usd(rates, usage.counts) if rates is not None else None

        span = state.span
        span.set_attributes(
            {
                "gen_ai.usage.input_tokens": usage.counts.input_tokens,
                "gen_ai.usage.output_tokens": usage.counts.output_tokens,
                "llm.token_count.prompt": usage.counts.input_tokens,
                "llm.token_count.completion": usage.counts.output_tokens,
                "llm.token_count.total": usage.counts.input_tokens + usage.counts.output_tokens,
                "gen_ai.usage.cache_read.input_tokens": usage.counts.cached_input_tokens,
                "gen_ai.usage.cache_creation.input_tokens": usage.counts.cache_write_tokens,
                "platform.usage.reasoning_tokens": usage.reasoning_tokens,
                "platform.usage.estimated": usage.estimated,
                "platform.latency_ms": latency_ms,
                "platform.status": status,
            }
        )
        if ttft_ms is not None:
            span.set_attribute("platform.ttft_ms", ttft_ms)
        output_messages = _response_messages(response)
        if output_messages and content_export_enabled() and span.is_recording():
            set_content(span, ATTR_OUTPUT_MESSAGES, messages_attribute(output_messages))
        reasons = _finish_reasons(response)
        if reasons:
            span.set_attribute("gen_ai.response.finish_reasons", reasons)
        if cost is not None:
            # [Own Prices] The tools cannot price every model (Phoenix showed $0): send ours
            span.set_attributes(
                {
                    "platform.cost_usd": float(cost),
                    "gen_ai.usage.cost": float(cost),
                    "llm.cost.total": float(cost),
                }
            )
        if error is not None and status == "error":
            span.set_status(Status(StatusCode.ERROR, error_description(error)))
            span.record_exception(error)
        elif status == "ok":
            span.set_status(Status(StatusCode.OK))
        trace_id, span_id = format_span_ids(span)
        span.end()

        ctx = state.ctx
        return LlmCall(
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
            agent_id=ctx.agent_id,
            agent_version_id=ctx.agent_version_id,
            eval_result_id=ctx.eval_result_id,
            session_id=ctx.session_id,
            trace_id=trace_id,
            span_id=span_id,
            kind=ctx.kind,
            provider_id=self.provider_id,
            provider_config_id=ctx.provider_config_id,
            provider_name=ctx.provider_name or self.provider_id,
            model=self.model_name,
            status=status,
            error_type=type(error).__name__ if error is not None else None,
            input_tokens=usage.counts.input_tokens,
            output_tokens=usage.counts.output_tokens,
            cached_input_tokens=usage.counts.cached_input_tokens,
            cache_write_tokens=usage.counts.cache_write_tokens,
            reasoning_tokens=usage.reasoning_tokens,
            usage_estimated=usage.estimated,
            cost_usd=cost,
            pricing_version=rates.version if rates is not None else None,
            latency_ms=latency_ms,
            ttft_ms=ttft_ms,
            started_at=state.started_at,
        )
