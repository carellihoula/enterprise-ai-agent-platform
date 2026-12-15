"""Tests for usage accounting, cost pricing, LLM span capture, and tenant isolation.

Covers the regression-critical paths of the observability stack: frozen cost
computation, usage capture on streamed calls (including cancellation), and the guarantee
that observability endpoints never expose another workspace's data.
"""

import asyncio
from collections.abc import AsyncIterator, Generator, Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, HumanMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.auth import AuthContext, get_auth_context
from app.core.database import Base, get_db
from app.core.observability import configure_tracer_provider
from app.core.permissions import ALL_PERMISSIONS
from app.main import app
from app.models.auth import User, Workspace, WorkspaceGroup, WorkspaceGroupMember
from app.models.entities import WorkspaceProviderConfig
from app.models.observability import LlmCall, ModelPrice, TraceSpan
from app.services.observability import usage_recorder
from app.services.observability.context import TelemetryContext, set_telemetry_context
from app.services.observability.export import export_processor
from app.services.observability.pricing import (
    PriceRates,
    UsageCounts,
    compute_cost_usd,
    price_cache,
)
from app.services.observability.span_exporter import span_to_row
from app.services.observability.tracing import (
    ATTR_INPUT_MESSAGES,
    ATTR_OUTPUT_MESSAGES,
    CONTENT_ATTRIBUTES,
    start_turn_span,
)
from app.services.observability.usage_recorder import UsageRecorderCallback

WS_A = "aaaaaaaa-0000-0000-0000-000000000001"
WS_B = "bbbbbbbb-0000-0000-0000-000000000002"
USER_ID = "cccccccc-0000-0000-0000-000000000003"


class _UsageReportingChatModel(BaseChatModel):
    """Fake chat model streaming three chunks and reporting usage on the last one."""

    chunks: list[str] = ["Hello", " world", "!"]
    delay_s: float = 0.0

    @property
    def _llm_type(self) -> str:
        """Returns the fake model type identifier."""
        return "usage-reporting-fake"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Returns a single message with usage metadata."""
        message = AIMessage(
            content="".join(self.chunks),
            usage_metadata={"input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        """Streams text chunks, attaching cache-aware usage to the final chunk."""
        for idx, text in enumerate(self.chunks):
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            usage: UsageMetadata | None = (
                UsageMetadata(
                    input_tokens=1000,
                    output_tokens=200,
                    total_tokens=1200,
                    input_token_details={"cache_read": 400},
                    output_token_details={"reasoning": 50},
                )
                if idx == len(self.chunks) - 1
                else None
            )
            chunk = ChatGenerationChunk(message=AIMessageChunk(content=text, usage_metadata=usage))
            if run_manager:
                await run_manager.on_llm_new_token(text, chunk=chunk)
            yield chunk

    def _stream(self, *args: Any, **kwargs: Any) -> Iterator[ChatGenerationChunk]:
        """Synchronous streaming is not exercised by these tests."""
        raise NotImplementedError


@pytest.fixture
def isolated_db(monkeypatch: pytest.MonkeyPatch) -> Generator[sessionmaker[Session], None, None]:
    """Provides an in-memory database wired into the usage recorder and API dependencies.

    Yields:
        sessionmaker[Session]: Session factory bound to the isolated database.
    """
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    monkeypatch.setattr(usage_recorder, "SessionLocal", factory)

    db = factory()
    db.add(User(id=USER_ID, email="owner@example.com", auth_provider="local"))
    db.add_all(
        [
            Workspace(id=WS_A, name="A", slug="ws-a", plan_tier="team", owner_id=USER_ID),
            Workspace(id=WS_B, name="B", slug="ws-b", plan_tier="team", owner_id=USER_ID),
        ]
    )
    db.commit()
    db.close()
    yield factory
    set_telemetry_context(None)


@pytest.fixture
def span_exporter() -> Generator[InMemorySpanExporter, None, None]:
    """Installs an in-memory tracer provider for the duration of a test.

    Yields:
        InMemorySpanExporter: Exporter collecting finished spans.
    """
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    configure_tracer_provider(provider)
    yield exporter
    configure_tracer_provider(None)


def test_cost_accounts_for_cache_reads_and_writes() -> None:
    """Verifies cached tokens use cache prices and are excluded from the input price."""
    rates = PriceRates(
        input_per_mtok=Decimal("4"),
        output_per_mtok=Decimal("20"),
        cache_read_per_mtok=Decimal("0.20"),
        cache_write_per_mtok=Decimal("5"),
    )
    usage = UsageCounts(
        input_tokens=1_000_000,
        output_tokens=100_000,
        cached_input_tokens=400_000,
        cache_write_tokens=100_000,
    )
    # [Expected] 500k * $4 + 400k * $0.20 + 100k * $5 + 100k * $20, per million tokens
    assert compute_cost_usd(rates, usage) == Decimal("4.58000000")


def test_missing_cache_prices_fall_back_to_input_price() -> None:
    """Verifies optional cache prices default to the input price."""
    rates = PriceRates(input_per_mtok=Decimal("1"), output_per_mtok=Decimal("2"))
    usage = UsageCounts(input_tokens=1_000_000, output_tokens=0, cached_input_tokens=500_000)
    assert compute_cost_usd(rates, usage) == Decimal("1.00000000")


def _add_price(factory: sessionmaker[Session], **fields: Any) -> None:
    """Stores a workspace model price in the isolated database.

    Args:
        factory (sessionmaker[Session]): Session factory of the isolated database.
        **fields (Any): ``ModelPrice`` column values.
    """
    db = factory()
    db.add(ModelPrice(**fields))
    db.commit()
    db.close()
    price_cache.invalidate_workspace(fields["workspace_id"])


@pytest.mark.asyncio
async def test_streamed_call_records_usage_row_and_llm_span(
    isolated_db: sessionmaker[Session], span_exporter: InMemorySpanExporter
) -> None:
    """Verifies a streamed call writes one priced usage row linked to its LLM span."""
    _add_price(
        isolated_db,
        workspace_id=WS_A,
        provider_id="anthropic",
        model="claude-sonnet-5-5",
        input_per_mtok=Decimal("2"),
        output_per_mtok=Decimal("10"),
        cache_read_per_mtok=Decimal("0.10"),
    )
    base = TelemetryContext(workspace_id=WS_A, user_id=USER_ID)
    turn_span, parent = start_turn_span(base, "Support Agent")
    set_telemetry_context(TelemetryContext(workspace_id=WS_A, user_id=USER_ID, otel_parent=parent))

    model = _UsageReportingChatModel(
        callbacks=[UsageRecorderCallback("anthropic", "claude-sonnet-5-5")]
    )
    async for _ in model.astream([HumanMessage(content="hi")]):
        pass
    turn_span.end()

    db = isolated_db()
    rows = db.query(LlmCall).all()
    db.close()
    assert len(rows) == 1
    row = rows[0]
    assert (row.input_tokens, row.output_tokens) == (1000, 200)
    assert (row.cached_input_tokens, row.reasoning_tokens) == (400, 50)
    assert row.usage_estimated is False and row.status == "ok"
    assert row.ttft_ms is not None
    # [Expected] 600 uncached * $2 + 400 * $0.10 + 200 * $10, per million tokens
    assert row.cost_usd == Decimal("0.00324000")

    llm_span = next(s for s in span_exporter.get_finished_spans() if s.name.startswith("chat "))
    assert llm_span.attributes is not None
    assert llm_span.attributes["gen_ai.usage.input_tokens"] == 1000
    assert row.span_id == format(llm_span.context.span_id, "016x")
    assert llm_span.parent is not None
    assert llm_span.parent.span_id == turn_span.get_span_context().span_id


async def _run_chat_call(question: str) -> None:
    """Runs one fake chat call inside a turn; spans land in the test exporter.

    Args:
        question (str): User message sent to the model.
    """
    base = TelemetryContext(workspace_id=WS_A, user_id=USER_ID)
    turn_span, parent = start_turn_span(base, "Support Agent", question)
    set_telemetry_context(TelemetryContext(workspace_id=WS_A, user_id=USER_ID, otel_parent=parent))
    model = _UsageReportingChatModel(callbacks=[UsageRecorderCallback("anthropic", "model-x")])
    async for _ in model.astream([HumanMessage(content=question)]):
        pass
    turn_span.end()


@pytest.mark.asyncio
async def test_content_is_not_exported_by_default(
    isolated_db: sessionmaker[Session],
    span_exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without "Include prompts and answers", exported spans carry no prompt or answer."""
    monkeypatch.setattr(export_processor, "include_content", False)
    await _run_chat_call("What is our refund policy?")
    for span in span_exporter.get_finished_spans():
        attrs = dict(span.attributes or {})
        assert ATTR_INPUT_MESSAGES not in attrs and ATTR_OUTPUT_MESSAGES not in attrs


@pytest.mark.asyncio
async def test_exported_content_is_masked_and_never_stored(
    isolated_db: sessionmaker[Session],
    span_exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With content export on, the tool gets masked prompts and answers; the app stores none."""
    monkeypatch.setattr(export_processor, "include_content", True)
    await _run_chat_call("Write to jane.doe@example.com about the refund")

    spans = span_exporter.get_finished_spans()
    llm = next(s for s in spans if s.name.startswith("chat "))
    turn = next(s for s in spans if s.name.startswith("invoke_agent"))
    llm_input = str(dict(llm.attributes or {})[ATTR_INPUT_MESSAGES])
    assert "refund" in llm_input and "jane.doe@example.com" not in llm_input
    assert "Hello world!" in str(dict(llm.attributes or {})[ATTR_OUTPUT_MESSAGES])
    assert "refund" in str(dict(turn.attributes or {})[ATTR_INPUT_MESSAGES])
    for span in (llm, turn):
        row = span_to_row(span)
        assert row is not None
        assert not set(row.attributes) & CONTENT_ATTRIBUTES


@pytest.mark.asyncio
async def test_cancelled_stream_still_records_partial_usage(
    isolated_db: sessionmaker[Session], span_exporter: InMemorySpanExporter
) -> None:
    """Verifies a client disconnect mid-stream records an estimated, cancelled call."""
    set_telemetry_context(TelemetryContext(workspace_id=WS_A))
    model = _UsageReportingChatModel(
        chunks=["word "] * 50,
        delay_s=0.01,
        callbacks=[UsageRecorderCallback("openai", "gpt-4o")],
    )

    async def consume() -> None:
        async for _ in model.astream([HumanMessage(content="tell me a story")]):
            pass

    task = asyncio.create_task(consume())
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    db = isolated_db()
    row = db.query(LlmCall).one()
    db.close()
    assert row.status == "cancelled"
    assert row.usage_estimated is True and row.output_tokens > 0


def test_span_exporter_ignores_spans_without_tenant(span_exporter: InMemorySpanExporter) -> None:
    """Verifies third-party spans without platform attributes are never persisted."""
    from app.core.observability import get_tracer

    get_tracer().start_span("SELECT users").end()
    assert span_to_row(span_exporter.get_finished_spans()[0]) is None


def test_background_job_trace_nests_steps_and_keeps_failures(
    span_exporter: InMemorySpanExporter,
) -> None:
    """Verifies a job trace groups its agent and tool spans and reports why a step failed."""
    from opentelemetry.trace import StatusCode

    from app.services.observability.tracing import (
        end_span,
        group_span,
        mark_span_failed,
        record_tool_span,
        start_root_span,
    )

    root, parent = start_root_span("Workflow Triage", WS_A, "workflow", "CHAIN")
    set_telemetry_context(TelemetryContext(workspace_id=WS_A, kind="workflow", otel_parent=parent))
    try:
        with group_span("invoke_agent Support", "agent", "AGENT") as step:
            from app.services.observability.context import get_telemetry_context

            record_tool_span(get_telemetry_context(), "calculator", 5, ok=True)
            mark_span_failed(step, "The model is unreachable.")
    finally:
        set_telemetry_context(None)
    end_span(root, RuntimeError("503 UNAVAILABLE for jane.doe@example.com"))

    spans = {span.name: span for span in span_exporter.get_finished_spans()}
    workflow, agent, tool = (
        spans["Workflow Triage"],
        spans["invoke_agent Support"],
        spans["execute_tool calculator"],
    )
    assert agent.parent is not None and agent.parent.span_id == workflow.context.span_id
    assert tool.parent is not None and tool.parent.span_id == agent.context.span_id
    assert tool.status.status_code == StatusCode.OK
    # [Regression] Closing the step must not turn the failure it recorded into a success
    assert agent.status.status_code == StatusCode.ERROR
    assert agent.status.description == "The model is unreachable."
    description = workflow.status.description or ""
    assert description.startswith("RuntimeError: 503 UNAVAILABLE")
    assert "jane.doe@example.com" not in description
    # [Tenant] The job trace lands in its workspace only
    row = span_to_row(workflow)
    assert row is not None and row.workspace_id == WS_A


def _seed_two_workspaces(factory: sessionmaker[Session]) -> None:
    """Inserts one priced call and one trace span in each workspace.

    Args:
        factory (sessionmaker[Session]): Session factory of the isolated database.
    """
    now = datetime.now(UTC) - timedelta(hours=1)
    db = factory()
    for ws, cost, trace_id in ((WS_A, "0.50", "a" * 32), (WS_B, "9.00", "b" * 32)):
        db.add(
            LlmCall(
                workspace_id=ws,
                provider_id="openai",
                model="gpt-4o",
                input_tokens=100,
                output_tokens=10,
                cost_usd=Decimal(cost),
                latency_ms=500,
                trace_id=trace_id,
                started_at=now,
            )
        )
        db.add(
            TraceSpan(
                span_id=trace_id[:16],
                trace_id=trace_id,
                workspace_id=ws,
                kind="turn",
                name="invoke_agent",
                started_at=now,
                duration_ms=900,
            )
        )
    db.commit()
    db.close()


def test_observability_endpoints_are_scoped_to_active_workspace(
    isolated_db: sessionmaker[Session],
) -> None:
    """Verifies a workspace never sees another workspace's usage, calls, or traces."""
    _seed_two_workspaces(isolated_db)

    def override_get_db() -> Generator[Session, None, None]:
        db = isolated_db()
        try:
            yield db
        finally:
            db.close()

    ctx = AuthContext(
        user_id=USER_ID,
        email="owner@example.com",
        full_name=None,
        is_superadmin=False,
        workspace_id=WS_A,
        workspace_name="A",
        workspace_plan="team",
        role="owner",
        permissions=ALL_PERMISSIONS,
        auth_method="jwt",
    )
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_auth_context] = lambda: ctx
    try:
        client = TestClient(app)
        summary = client.get("/api/v1/observability/summary").json()
        assert summary["calls"] == 1
        assert summary["cost_usd"] == pytest.approx(0.5)

        calls = client.get("/api/v1/observability/calls").json()
        assert [c["trace_id"] for c in calls["items"]] == ["a" * 32]

        assert client.get(f"/api/v1/observability/traces/{'a' * 32}").status_code == 200
        assert client.get(f"/api/v1/observability/traces/{'b' * 32}").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_observability_requires_permission(isolated_db: sessionmaker[Session]) -> None:
    """Verifies members without ``observability:read`` are rejected."""
    ctx = AuthContext(
        user_id=USER_ID,
        email="member@example.com",
        full_name=None,
        is_superadmin=False,
        workspace_id=WS_A,
        workspace_name="A",
        workspace_plan="team",
        role="member",
        permissions=frozenset({"chat:run"}),
        auth_method="jwt",
    )
    app.dependency_overrides[get_auth_context] = lambda: ctx
    try:
        assert TestClient(app).get("/api/v1/observability/summary").status_code == 403
    finally:
        app.dependency_overrides.clear()


def _client_for(
    factory: sessionmaker[Session], workspace_id: str, permissions: frozenset[str]
) -> TestClient:
    """Builds a TestClient authenticated on a workspace with the given permissions.

    Args:
        factory (sessionmaker[Session]): Session factory of the isolated database.
        workspace_id (str): Active workspace of the caller.
        permissions (frozenset[str]): Effective permissions of the caller.

    Returns:
        TestClient: Client whose dependencies are overridden; caller clears overrides.
    """

    def override_get_db() -> Generator[Session, None, None]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    ctx = AuthContext(
        user_id=USER_ID,
        email="owner@example.com",
        full_name=None,
        is_superadmin=False,
        workspace_id=workspace_id,
        workspace_name="WS",
        workspace_plan="team",
        role="owner",
        permissions=permissions,
        auth_method="jwt",
    )
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_auth_context] = lambda: ctx
    return TestClient(app)


def test_price_upsert_backfills_only_unpriced_calls_of_own_workspace(
    isolated_db: sessionmaker[Session],
) -> None:
    """Verifies a new price prices past unpriced calls without touching other workspaces."""
    now = datetime.now(UTC) - timedelta(hours=1)
    db = isolated_db()
    for ws in (WS_A, WS_B):
        db.add(
            LlmCall(
                workspace_id=ws,
                provider_id="gemini",
                model="models/gemini-3.5-flash-lite",
                input_tokens=1_000_000,
                output_tokens=1_000_000,
                started_at=now,
            )
        )
    db.commit()
    db.close()

    client = _client_for(isolated_db, WS_A, ALL_PERMISSIONS)
    try:
        overview = client.get("/api/v1/observability/prices").json()
        assert [
            (m["provider_id"], m["model"], m["calls"], m["can_price"])
            for m in overview["unpriced_models"]
        ] == [("gemini", "gemini-3.5-flash-lite", 1, True)]
        saved = client.put(
            "/api/v1/observability/prices",
            json={
                "provider_id": "Gemini",
                "model": "gemini-3.5-flash-lite",
                "input_per_mtok": "0.10",
                "output_per_mtok": "0.40",
            },
        )
        assert saved.status_code == 200
        assert saved.json()["backfilled_calls"] == 1
        assert client.get("/api/v1/observability/prices").json()["unpriced_models"] == []
    finally:
        app.dependency_overrides.clear()

    db = isolated_db()
    costs = {c.workspace_id: c.cost_usd for c in db.query(LlmCall).all()}
    db.close()
    assert costs[WS_A] == Decimal("0.50000000")
    assert costs[WS_B] is None


def test_price_write_requires_agents_write(isolated_db: sessionmaker[Session]) -> None:
    """Verifies read-only observers cannot change prices."""
    client = _client_for(isolated_db, WS_A, frozenset({"observability:read"}))
    try:
        assert client.get("/api/v1/observability/prices").status_code == 200
        denied = client.put(
            "/api/v1/observability/prices",
            json={"provider_id": "openai", "model": "x", "input_per_mtok": 1, "output_per_mtok": 1},
        )
        assert denied.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_timeseries_returns_every_bucket_of_the_range(isolated_db: sessionmaker[Session]) -> None:
    """Verifies empty days are returned as zeros so the chart keeps a stable axis."""
    _seed_two_workspaces(isolated_db)
    client = _client_for(isolated_db, WS_A, ALL_PERMISSIONS)
    try:
        end = datetime.now(UTC)
        points = client.get(
            "/api/v1/observability/timeseries",
            params={"start": (end - timedelta(days=7)).isoformat(), "end": end.isoformat()},
        ).json()
    finally:
        app.dependency_overrides.clear()
    assert len(points) == 8
    assert sum(p["calls"] for p in points) == 1


def test_usage_can_be_scoped_to_a_user_or_a_group(isolated_db: sessionmaker[Session]) -> None:
    """Verifies user and group scopes, the Users dimension, and foreign-group rejection."""
    other_user = "dddddddd-0000-0000-0000-000000000004"
    now = datetime.now(UTC) - timedelta(hours=1)
    db = isolated_db()
    db.add(User(id=other_user, email="bob@example.com", full_name="Bob", auth_provider="local"))
    db.flush()
    for uid, tokens in ((USER_ID, 100), (other_user, 900)):
        db.add(
            LlmCall(
                workspace_id=WS_A,
                user_id=uid,
                provider_id="openai",
                model="gpt-4o",
                input_tokens=tokens,
                output_tokens=0,
                started_at=now,
            )
        )
    group_a = WorkspaceGroup(workspace_id=WS_A, name="Marketing")
    group_b = WorkspaceGroup(workspace_id=WS_B, name="Foreign")
    db.add_all([group_a, group_b])
    db.flush()
    db.add(WorkspaceGroupMember(group_id=group_a.id, user_id=other_user))
    db.commit()
    group_a_id, group_b_id = group_a.id, group_b.id
    db.close()

    client = _client_for(isolated_db, WS_A, ALL_PERMISSIONS)
    try:
        url = "/api/v1/observability/summary"
        assert client.get(url).json()["input_tokens"] == 1000
        assert client.get(url, params={"user_id": USER_ID}).json()["input_tokens"] == 100
        assert client.get(url, params={"group_id": group_a_id}).json()["input_tokens"] == 900
        assert client.get(url, params={"group_id": group_b_id}).status_code == 404
        both = client.get(url, params={"user_id": USER_ID, "group_id": group_a_id})
        assert both.status_code == 400

        users = client.get("/api/v1/observability/breakdown", params={"dimension": "user"}).json()
        assert [(u["label"], u["tokens"]) for u in users] == [
            ("Bob", 900),
            ("owner@example.com", 100),
        ]
    finally:
        app.dependency_overrides.clear()


class _ToolCallOnlyChatModel(_UsageReportingChatModel):
    """Fake agent-loop step that streams a tool call and no text."""

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        """Streams a single tool-call chunk with usage metadata."""
        chunk = ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                tool_call_chunks=[
                    {"name": "web_search", "args": '{"q": "x"}', "id": "call_1", "index": 0}
                ],
                usage_metadata={"input_tokens": 50, "output_tokens": 24, "total_tokens": 74},
            )
        )
        if run_manager:
            await run_manager.on_llm_new_token("", chunk=chunk)
        yield chunk


@pytest.mark.asyncio
async def test_tool_call_only_step_records_ttft(
    isolated_db: sessionmaker[Session], span_exporter: InMemorySpanExporter
) -> None:
    """Verifies a step answering with only a tool call still gets a time to first output."""
    set_telemetry_context(TelemetryContext(workspace_id=WS_A))
    model = _ToolCallOnlyChatModel(callbacks=[UsageRecorderCallback("gemini", "gemini-x")])
    async for _ in model.astream([HumanMessage(content="search")]):
        pass

    db = isolated_db()
    row = db.query(LlmCall).one()
    db.close()
    assert row.ttft_ms is not None
    assert row.output_tokens == 24


def test_custom_providers_serving_same_model_have_separate_prices(
    isolated_db: sessionmaker[Session],
) -> None:
    """Verifies prices are keyed by provider configuration, not by the shared model name."""
    now = datetime.now(UTC) - timedelta(hours=1)
    db = isolated_db()
    ollama = WorkspaceProviderConfig(
        workspace_id=WS_A, provider_id="custom", custom_name="Ollama", models=["llama-3"]
    )
    gateway = WorkspaceProviderConfig(
        workspace_id=WS_A, provider_id="custom", custom_name="Gateway", models=["llama-3"]
    )
    db.add_all([ollama, gateway])
    db.flush()
    for cfg in (ollama, gateway):
        db.add(
            LlmCall(
                workspace_id=WS_A,
                provider_id="custom",
                provider_config_id=cfg.id,
                provider_name=cfg.custom_name,
                model="llama-3",
                input_tokens=1_000_000,
                output_tokens=0,
                started_at=now,
            )
        )
    db.commit()
    ollama_id, gateway_id = ollama.id, gateway.id
    db.close()

    client = _client_for(isolated_db, WS_A, ALL_PERMISSIONS)
    try:
        overview = client.get("/api/v1/observability/prices").json()
        assert sorted(m["provider_name"] for m in overview["unpriced_models"]) == [
            "Gateway",
            "Ollama",
        ]
        assert {p["name"] for p in overview["providers"]} == {"Gateway", "Ollama"}
        saved = client.put(
            "/api/v1/observability/prices",
            json={
                "provider_config_id": gateway_id,
                "model": "llama-3",
                "input_per_mtok": "2",
                "output_per_mtok": "2",
            },
        )
        assert saved.status_code == 200
        assert saved.json()["price"]["provider_name"] == "Gateway"
        assert saved.json()["backfilled_calls"] == 1
        bare_custom = client.put(
            "/api/v1/observability/prices",
            json={
                "provider_id": "custom",
                "model": "llama-3",
                "input_per_mtok": 1,
                "output_per_mtok": 1,
            },
        )
        assert bare_custom.status_code == 400
    finally:
        app.dependency_overrides.clear()

    db = isolated_db()
    costs = {c.provider_config_id: c.cost_usd for c in db.query(LlmCall).all()}
    db.close()
    assert costs[gateway_id] == Decimal("2.00000000")
    assert costs[ollama_id] is None


def test_custom_provider_names_are_unique_and_not_reserved(
    isolated_db: sessionmaker[Session],
) -> None:
    """Verifies custom names reject built-in identifiers and case-insensitive duplicates."""
    client = _client_for(isolated_db, WS_A, ALL_PERMISSIONS)
    body = {"provider_id": "custom", "models": ["m"], "base_url": "http://localhost:1/v1"}
    try:
        assert (
            client.post("/api/v1/models/custom", json={**body, "custom_name": "OpenAI"}).status_code
            == 400
        )
        assert client.post(
            "/api/v1/models/custom", json={**body, "custom_name": "Ollama"}
        ).status_code in (200, 201)
        assert (
            client.post("/api/v1/models/custom", json={**body, "custom_name": "ollama"}).status_code
            == 409
        )
    finally:
        app.dependency_overrides.clear()
