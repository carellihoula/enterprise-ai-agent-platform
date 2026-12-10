"""Critical tests for the LiteLLM gateway: the model catalog, catalog prices, the gateway
choice, and a real streamed tool loop through LiteLLM against a local OpenAI-compatible
server."""

import json
import threading
from collections.abc import Generator
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from langchain_core.messages import HumanMessage
from langchain_core.tools import StructuredTool

from app.core.database import SessionLocal
from app.engine.langchain_tools import _retries_itself, run_agent_tool_loop
from app.models.observability import ModelPrice
from app.providers.llm import model_catalog
from app.providers.llm.base import ModelConfig
from app.providers.llm.langchain_provider import LangChainModelProvider, _accepts_reasoning
from app.services.observability.pricing import price_cache, resolve_rates
from tests.conftest import TEST_WORKSPACE_ID, ensure_test_tenant_in_db


def test_catalog_knows_prices_and_never_borrows_another_vendors_model() -> None:
    """Known models get their list price; a name listed under another vendor is not matched."""
    mini = model_catalog.lookup("openai", "gpt-4o-mini")
    assert mini is not None and mini.input_per_mtok == Decimal("0.15")
    assert model_catalog.lookup("gemini", "gemini-2.5-flash") is not None
    assert model_catalog.lookup("anthropic", "gpt-4o-mini") is None
    assert model_catalog.lookup("custom", "gpt-4o-mini") is None
    assert model_catalog.lookup("openai", "model-that-does-not-exist") is None


def test_reasoning_parameters_follow_the_catalog_then_fall_back_to_the_name() -> None:
    """The catalog decides for models it lists; unknown models keep reasoning enabled."""
    assert _accepts_reasoning("openai", "gpt-4o-mini") is False
    assert _accepts_reasoning("openai", "gpt-5") is True
    assert _accepts_reasoning("openai", "gpt-4-brand-new-variant") is False
    assert _accepts_reasoning("openai", "o9-future") is True
    assert _accepts_reasoning("anthropic", "claude-future-model") is True


@pytest.fixture
def clean_prices() -> Generator[None, None, None]:
    """Clears the price cache around a test and removes the prices it created."""
    ensure_test_tenant_in_db()
    price_cache.invalidate_workspace(TEST_WORKSPACE_ID)
    yield
    with SessionLocal() as db:
        db.query(ModelPrice).filter(
            ModelPrice.workspace_id == TEST_WORKSPACE_ID, ModelPrice.model == "gpt-4o-mini"
        ).delete()
        db.commit()
    price_cache.invalidate_workspace(TEST_WORKSPACE_ID)


def test_catalog_prices_apply_until_the_workspace_sets_its_own(
    clean_prices: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Costs show from the first call; a workspace price wins; the catalog can be switched off."""
    with SessionLocal() as db:
        rates = resolve_rates(db, TEST_WORKSPACE_ID, "openai", None, "gpt-4o-mini")
        assert rates is not None and rates.version.startswith("catalog:litellm-")
        assert rates.input_per_mtok == Decimal("0.15")

        db.add(
            ModelPrice(
                workspace_id=TEST_WORKSPACE_ID,
                provider_id="openai",
                model="gpt-4o-mini",
                input_per_mtok=Decimal("0.10"),
                output_per_mtok=Decimal("0.40"),
            )
        )
        db.commit()
        price_cache.invalidate_workspace(TEST_WORKSPACE_ID)
        own = resolve_rates(db, TEST_WORKSPACE_ID, "openai", None, "gpt-4o-mini")
        assert own is not None and own.input_per_mtok == Decimal("0.10")
        assert not own.version.startswith("catalog:")

        monkeypatch.setenv("MODEL_CATALOG_PRICES", "false")
        price_cache.invalidate_workspace(TEST_WORKSPACE_ID)
        assert resolve_rates(db, TEST_WORKSPACE_ID, "anthropic", None, "claude-sonnet-4-5") is None


def test_the_gateway_is_opt_in_and_never_used_for_local_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Native clients by default; with the gateway, cloud providers use ChatLiteLLM."""
    config = ModelConfig(provider_id="anthropic", model_name="claude-sonnet-4-5", api_key="k")
    assert type(LangChainModelProvider(config).chat_model).__name__ != "ChatLiteLLM"

    monkeypatch.setenv("MODEL_GATEWAY", "litellm")
    thinking = config.model_copy(update={"enable_reasoning": True, "reasoning_effort": "high"})
    model: Any = LangChainModelProvider(thinking).chat_model
    assert type(model).__name__ == "ChatLiteLLM"
    assert model.model == "anthropic/claude-sonnet-4-5" and model.max_retries == 0
    assert model.model_kwargs["reasoning_effort"] == "high" and model.temperature == 1.0
    assert model.model_kwargs["drop_params"] is True
    assert _retries_itself(model.bind_tools([])) is True

    plain: Any = LangChainModelProvider(
        ModelConfig(provider_id="openai", model_name="gpt-4o-mini", enable_reasoning=True)
    ).chat_model
    assert "reasoning_effort" not in plain.model_kwargs

    local = ModelConfig(provider_id="ollama", model_name="llama3", base_url="http://x:11434/v1")
    assert type(LangChainModelProvider(local).chat_model).__name__ == "ChatOpenAI"


def _sse(chunks: list[dict[str, Any]]) -> bytes:
    """Encodes chat completion chunks as a server-sent event stream."""
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
    return body.encode()


def _chunk(delta: dict[str, Any], finish: str | None = None) -> dict[str, Any]:
    """Builds one OpenAI chat completion chunk."""
    return {
        "id": "c1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "gpt-4o-mini",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }


def _usage(prompt: int, completion: int) -> dict[str, Any]:
    """Builds the final usage chunk of a stream."""
    return {
        "id": "c1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "gpt-4o-mini",
        "choices": [],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
        },
    }


_TURNS = [
    [
        _chunk(
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "index": 0,
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "weather", "arguments": ""},
                    }
                ],
            }
        ),
        _chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"city": '}}]}),
        _chunk({"tool_calls": [{"index": 0, "function": {"arguments": '"Paris"}'}}]}),
        _chunk({}, "tool_calls"),
        _usage(40, 12),
    ],
    [
        _chunk({"role": "assistant", "reasoning_content": "The tool says sunny."}),
        _chunk({"content": "Sunny "}),
        _chunk({"content": "in Paris."}),
        _chunk({}, "stop"),
        _usage(60, 8),
    ],
]


@pytest.fixture
def fake_provider() -> Generator[dict[str, Any], None, None]:
    """Serves scripted streamed turns on a local OpenAI-compatible endpoint."""
    state: dict[str, Any] = {"requests": []}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", 0))
            state["requests"].append(json.loads(self.rfile.read(length)))
            body = _sse(_TURNS[min(len(state["requests"]), len(_TURNS)) - 1])
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: Any) -> None:
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state["base_url"] = f"http://127.0.0.1:{server.server_port}/v1"
    yield state
    server.shutdown()


@pytest.mark.asyncio
async def test_a_tool_loop_streams_through_the_gateway(
    fake_provider: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Streamed tool call, reasoning, text and token usage all survive the LiteLLM path."""
    monkeypatch.setenv("MODEL_GATEWAY", "litellm")
    calls: list[str] = []

    def weather(city: str) -> str:
        calls.append(city)
        return "sunny"

    tool = StructuredTool.from_function(func=weather, name="weather", description="Weather")
    provider = LangChainModelProvider(
        ModelConfig(
            provider_id="openai",
            model_name="gpt-4o-mini",
            api_key="sk-local-test",
            base_url=fake_provider["base_url"],
        )
    )

    events = [
        e
        async for e in run_agent_tool_loop(
            provider.chat_model,
            [HumanMessage(content="Weather in Paris?")],
            [tool],
            review_answers=False,
        )
    ]

    assert calls == ["Paris"]
    preparing = [e for e in events if e["type"] == "tool_preparing"]
    assert preparing and preparing[-1]["args_text"] == '{"city": "Paris"}'
    thinking = "".join(e["delta"] for e in events if e["type"] == "think_delta")
    assert "sunny" in thinking
    answer = "".join(e["delta_content"] for e in events if e["type"] == "token")
    assert answer == "Sunny in Paris."
    first, second = fake_provider["requests"]
    assert first["stream"] is True and first["tools"][0]["function"]["name"] == "weather"
    assert second["messages"][-1]["role"] == "tool"

    # [Cost Tracking] Token usage reaches the end of a stream, where costs are recorded
    merged: Any = None
    async for chunk in provider.chat_model.astream([HumanMessage(content="Again?")]):
        merged = chunk if merged is None else merged + chunk
    assert merged.usage_metadata["total_tokens"] == 68
