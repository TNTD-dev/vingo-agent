"""Kiểm tra trace thật qua generator, model giả và backend HTTP giả."""

import json
import logging
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode
from pydantic_ai import Agent, RunContext
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from tests.agent_tokens import agent_headers
from tests.unit import test_turn_loop
from vingo_agent.actions import confirm, execution, lookup
from vingo_agent.agents import factory
from vingo_agent.agents import orchestrator as o
from vingo_agent.clients.backend import BackendClient
from vingo_agent.config import Settings
from vingo_agent.context import builder, compaction
from vingo_agent.observability import tracing
from vingo_agent.observability.logging import ALLOWED_FIELDS
from vingo_agent.schemas.chat import SendMessageRequest
from vingo_agent.tools.base import ToolError, TurnDeps

turn_env = test_turn_loop.turn_env

SECRET = "SECRET-0901234567"
TOKEN = "trace-token-canary"
CUSTOM_KINDS = {
    "chat.turn": "CHAIN",
    "context.build": "CHAIN",
    "context.compact": "CHAIN",
    "response.check": "GUARDRAIL",
    "backend.http": "TOOL",
    "action.confirm": "CHAIN",
    "lookup": "TOOL",
}


@pytest.fixture
def traces(monkeypatch, request):
    include_content = getattr(request, "param", False)
    settings = Settings(
        otel_exporter_endpoint="http://localhost:6006" if include_content else "",
        otel_include_content=include_content,
    )
    monkeypatch.setattr(tracing, "OTLPSpanExporter", Mock(return_value=InMemorySpanExporter()))
    monkeypatch.setattr(tracing, "get_settings", lambda: settings)
    previous = tracing._provider
    provider = tracing.configure_tracing()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(tracing.FilteringExporter(exporter)))
    yield exporter
    Agent.instrument_all(False)
    provider.shutdown()
    monkeypatch.setattr(tracing, "_provider", previous)


async def traced_turn(turn_env, monkeypatch, respx_mock, *, fallback=False, mid_stream=False):
    principal, cid, tid, mocks = turn_env
    token = agent_headers(principal.user_id, principal.role.value)["Authorization"][7:]
    principal = replace(principal, agent_token=token)
    monkeypatch.setattr(o, "build_context", builder.build_context)
    monkeypatch.setattr(
        builder,
        "load_context",
        AsyncMock(return_value=({"content": SECRET}, [{"turn_id": tid, "kind": "USER", "content": {"text": SECRET}}])),
    )
    respx_mock.get(url__regex=r".*/events.*").respond(200, json={"private": SECRET})

    async def search(ctx: RunContext[TurnDeps], query: str):
        return await ctx.deps.backend.read("searchEvents", query={"query": query})

    async def respond(messages, info):
        if any(p.part_kind == "tool-return" for m in messages for p in m.parts):
            yield "Đã giữ vé 100.000 VND"
        else:
            yield {0: DeltaToolCall(name="search", json_args=json.dumps({"query": SECRET}), tool_call_id="call1")}

    async def fail(messages, info):
        if mid_stream and any(p.part_kind == "tool-return" for m in messages for p in m.parts):
            yield "Đoạn lỗi"
        if messages:
            raise ConnectionError(SECRET)
        yield "unused"

    model = FunctionModel(stream_function=respond)
    if fallback:
        model = factory.build_model(FunctionModel(stream_function=fail), model)
    monkeypatch.setattr(o, "build_model", lambda *a: model)
    monkeypatch.setattr(o, "build_agent", lambda role, model, **kw: Agent(model, deps_type=TurnDeps, tools=[search]))
    request = SendMessageRequest(command_id=uuid4(), text=SECRET)
    events = [e async for e in await o.run_turn(conversation_id=cid, request=request, principal=principal)]
    assert events[-1].type == "turn.completed"
    return cid, principal.agent_token


async def test_turn_trace_hasSpanTree(traces, turn_env, monkeypatch, respx_mock):
    cid, _ = await traced_turn(turn_env, monkeypatch, respx_mock)
    spans = traces.get_finished_spans()
    root = next(s for s in spans if s.name == "chat.turn")
    backend = next(s for s in spans if s.name == "backend.http")
    by_id = {s.context.span_id: s for s in spans}
    ancestors = []
    current = backend
    while current.parent:
        current = by_id[current.parent.span_id]
        ancestors.append(current)
    assert ancestors[-1] == root
    assert any("tool" in s.name.lower() for s in ancestors)
    agent = next(s for s in ancestors if s.name.startswith("invoke_agent"))
    model_spans = [s for s in spans if s.name.startswith("chat ")]
    assert model_spans
    assert all(s.parent.span_id == agent.context.span_id for s in model_spans)
    assert len({s.context.trace_id for s in spans}) == 1
    assert root.attributes["session.id"] == str(cid)
    assert root.attributes["outcome"] == "COMPLETED"
    assert {"context.build", "context.compact", "response.check"} <= {s.name for s in spans}


@pytest.mark.parametrize("traces", [False, True], indirect=True)
async def test_trace_excludesSensitiveContent(traces, turn_env, monkeypatch, respx_mock):
    _, token = await traced_turn(turn_env, monkeypatch, respx_mock)
    for s in traces.get_finished_spans():
        serialized = repr(
            (s.name, dict(s.attributes), [(e.name, dict(e.attributes)) for e in s.events], s.status.description)
        )
        # Agent token không bao giờ vào trace, kể cả khi bật cờ dev.
        assert token not in serialized
        if not Agent._instrument_default.include_content:
            assert SECRET not in serialized


@pytest.mark.parametrize("traces", [True], indirect=True)
async def test_trace_recordsTurnAndBackendContent_whenDevFlagOnLocal(traces, turn_env, monkeypatch, respx_mock):
    await traced_turn(turn_env, monkeypatch, respx_mock)
    spans = traces.get_finished_spans()
    root = next(s for s in spans if s.name == "chat.turn")
    # Tin nhắn user vào trace sau khi đã che SĐT.
    assert root.attributes["input.value"] == o.redact(SECRET)
    assert root.attributes["output.value"] == "Đã giữ vé 100.000 VND"
    backend = next(s for s in spans if s.name == "backend.http")
    assert SECRET in backend.attributes["input.value"]
    assert backend.attributes["input.mime_type"] == "application/json"
    assert SECRET in backend.attributes["output.value"]


@pytest.mark.parametrize("traces", [True], indirect=True)
async def test_confirm_trace_recordsOutcome_whenDevFlagOnLocal(traces, monkeypatch, respx_mock, turn_env):
    await traced_confirmation(monkeypatch, respx_mock, turn_env, 200)
    root = next(s for s in traces.get_finished_spans() if s.name == "action.confirm")
    assert "SUCCEEDED" in root.attributes["output.value"]
    assert "BUTTON" in root.attributes["input.value"]
    for s in traces.get_finished_spans():
        assert TOKEN not in repr(dict(s.attributes))


def test_setContent_truncatesLongValue(monkeypatch):
    monkeypatch.setattr(tracing, "_content_enabled", True)
    current = Mock()
    tracing.set_content(current, output="x" * (tracing.MAX_CONTENT_CHARS + 10))
    value = current.set_attribute.call_args_list[0].args[1]
    assert len(value) < tracing.MAX_CONTENT_CHARS + 20
    assert value.endswith("[cắt bớt]")


async def test_trace_stripsExceptionMessage_whenBackendFails(traces, respx_mock):
    url = "http://backend/events"
    respx_mock.get(url).mock(side_effect=httpx.ConnectError(f"{url}?id={SECRET}"))
    client = BackendClient(Settings(backend_url="http://backend"), TOKEN)
    try:
        with pytest.raises(ToolError):
            await client.read("searchEvents")
        # Mô phỏng exception tự ghi bởi thư viện model/tool.
        with tracing.span("library") as s:
            s.record_exception(httpx.ConnectError(SECRET))
            s.set_status(Status(StatusCode.ERROR, SECRET))
    finally:
        await client.aclose()
    spans = traces.get_finished_spans()
    backend = next(s for s in spans if s.name == "backend.http")
    assert backend.status.status_code == StatusCode.ERROR
    assert backend.attributes["outcome"] == "NETWORK_ERROR"
    assert backend.attributes["error_code"] == "ConnectError"
    for s in spans:
        assert not s.events
        assert s.status.description is None
        assert SECRET not in repr(dict(s.attributes))


def test_tracing_disabled_whenEndpointEmpty(monkeypatch):
    monkeypatch.setattr(tracing, "get_settings", lambda: Settings(otel_exporter_endpoint=""))
    exporter = Mock()
    monkeypatch.setattr(tracing, "OTLPSpanExporter", exporter)
    previous = tracing._provider
    provider = tracing.configure_tracing()
    try:
        exporter.assert_not_called()
    finally:
        Agent.instrument_all(False)
        provider.shutdown()
        monkeypatch.setattr(tracing, "_provider", previous)


async def test_turn_completedLog_hasAllowedFields(traces, turn_env, monkeypatch, respx_mock, caplog):
    with caplog.at_level(logging.INFO):
        _, token = await traced_turn(turn_env, monkeypatch, respx_mock)
    assert token not in caplog.text
    fields = next(r.fields for r in caplog.records if r.getMessage() == "turn.completed")
    assert {"turn_id", "role", "outcome", "duration_ms"} <= fields.keys()
    assert fields.keys() <= ALLOWED_FIELDS
    assert fields["duration_ms"] >= 0


async def traced_confirmation(monkeypatch, respx_mock, turn_env, status, *, resolve=False):
    principal, cid, tid, mocks = turn_env
    action_id = uuid4()
    row = {
        "conversation_id": cid,
        "version": 1,
        "state": "PENDING",
        "operation": "RESEND_MY_TICKET",
        "expires_at": datetime.now(UTC) + timedelta(minutes=1),
        "payload": {"path": {"ticket_id": str(uuid4())}},
        "display": {},
    }
    conn = AsyncMock()
    result = Mock()
    result.mappings.return_value.one_or_none.return_value = None
    conn.execute.return_value = result
    conn.scalar.return_value = action_id

    @asynccontextmanager
    async def transaction():
        yield conn

    monkeypatch.setattr(confirm, "transaction", transaction)
    monkeypatch.setattr(confirm, "_lock", AsyncMock(return_value=row))
    monkeypatch.setattr(
        execution,
        "load",
        AsyncMock(return_value={**row, "state": "CONFIRMED", "execution_state": "RUNNING", "idempotency_key": uuid4()}),
    )

    async def save(action_id, row, outcome, **kwargs):
        return outcome

    monkeypatch.setattr(execution, "save", save)
    respx_mock.post(url__regex=r".*/tickets/.*/resend").respond(status, json={})
    client = BackendClient(Settings(backend_url="http://backend"), TOKEN)
    try:
        actual, _ = await confirm.confirm(
            action_id=action_id, version=1, principal=principal, via=confirm.ConfirmedVia.BUTTON, backend=client
        )
        if resolve:
            execution.load.return_value["execution_state"] = "UNKNOWN"
            await lookup.resolve(action_id, backend=client)
        return actual
    finally:
        await client.aclose()


@pytest.mark.parametrize("status,outcome", [(200, "SUCCEEDED"), (422, "FAILED"), (503, "UNKNOWN")])
async def test_confirm_trace_hasActionSpan(traces, monkeypatch, respx_mock, turn_env, caplog, status, outcome):
    with caplog.at_level(logging.INFO):
        actual = await traced_confirmation(monkeypatch, respx_mock, turn_env, status)
    assert actual[0] == outcome
    spans = traces.get_finished_spans()
    root = next(s for s in spans if s.name == "action.confirm")
    backend = next(s for s in spans if s.name == "backend.http")
    assert backend.parent.span_id == root.context.span_id
    assert backend.context.trace_id == root.context.trace_id
    assert root.attributes["outcome"] == outcome
    fields = next(r.fields for r in caplog.records if r.getMessage() == "action.executed")
    assert {"action_id", "operation", "outcome", "duration_ms"} <= fields.keys()
    assert fields.keys() <= ALLOWED_FIELDS
    assert fields["outcome"] == outcome


def test_span_dropsAttributesOutsideAllowlist(traces):
    with tracing.span("safe", turn_id="turn", body=SECRET, token=TOKEN):
        pass
    assert dict(traces.get_finished_spans()[0].attributes) == {
        "turn_id": "turn",
        "openinference.span.kind": "UNKNOWN",
    }


@pytest.mark.parametrize("key,headers", [("", {}), ("phoenix-secret", {"Authorization": "Bearer phoenix-secret"})])
def test_tracing_configuresPhoenixEndpointAndAuth(monkeypatch, key, headers):
    monkeypatch.setattr(
        tracing,
        "get_settings",
        lambda: Settings(
            otel_exporter_endpoint="http://localhost:6006/", phoenix_api_key=key, otel_project_name="test-project"
        ),
    )
    exporter = Mock()
    monkeypatch.setattr(tracing, "OTLPSpanExporter", exporter)
    previous = tracing._provider
    provider = tracing.configure_tracing()
    try:
        exporter.assert_called_once_with(endpoint="http://localhost:6006/v1/traces", headers=headers)
        assert provider.resource.attributes["service.name"] == "vingo-agent"
        assert provider.resource.attributes["openinference.project.name"] == "test-project"
    finally:
        Agent.instrument_all(False)
        provider.shutdown()
        monkeypatch.setattr(tracing, "_provider", previous)


async def test_turn_completedLog_onStreamClose(traces, turn_env, caplog):
    principal, cid, tid, mocks = turn_env
    with caplog.at_level(logging.INFO):
        stream = await o.run_turn(
            conversation_id=cid, request=SendMessageRequest(command_id=uuid4(), text="Xin chào"), principal=principal
        )
        await anext(stream)
        await stream.aclose()
    fields = next(r.fields for r in caplog.records if r.getMessage() == "turn.completed")
    assert fields["outcome"] == "FAILED"
    assert traces.get_finished_spans()[0].attributes["outcome"] == "FAILED"


@pytest.mark.parametrize(
    "endpoint,flag,expected",
    [
        ("http://localhost:6006", True, True),
        ("http://127.0.0.1:6006", True, True),
        ("http://localhost:6006", False, False),
        ("https://phoenix.staging.vingo.vn", True, False),
        ("", True, False),
    ],
)
def test_includeContent_onlyWhenFlagAndLocalEndpoint(endpoint, flag, expected):
    settings = Settings(otel_exporter_endpoint=endpoint, otel_include_content=flag)
    assert tracing.include_content(settings) is expected


def test_tracing_keepsContentOff_whenFlagSetOnRemoteEndpoint(monkeypatch):
    monkeypatch.setattr(
        tracing,
        "get_settings",
        lambda: Settings(otel_exporter_endpoint="https://phoenix.staging.vingo.vn", otel_include_content=True),
    )
    monkeypatch.setattr(tracing, "OTLPSpanExporter", Mock())
    previous = tracing._provider
    provider = tracing.configure_tracing()
    try:
        assert Agent._instrument_default.include_content is False
    finally:
        Agent.instrument_all(False)
        provider.shutdown()
        monkeypatch.setattr(tracing, "_provider", previous)


@pytest.mark.parametrize("fallback,mid_stream", [(False, False), (True, False), (True, True)])
async def test_customSpans_haveOpeninferenceKind(traces, turn_env, monkeypatch, respx_mock, fallback, mid_stream):
    await traced_turn(turn_env, monkeypatch, respx_mock, fallback=fallback, mid_stream=mid_stream)
    await traced_confirmation(monkeypatch, respx_mock, turn_env, 503, resolve=True)
    custom = [span for span in traces.get_finished_spans() if span.name in CUSTOM_KINDS]
    assert {span.name for span in custom} == CUSTOM_KINDS.keys()
    assert sum(span.name == "lookup" for span in custom) >= 2
    for span in custom:
        assert span.attributes["openinference.span.kind"] == CUSTOM_KINDS[span.name]
        assert span.attributes.keys() <= tracing.ALLOWED_ATTRIBUTES
    turn = next(span.attributes for span in custom if span.name == "chat.turn")
    assert turn["tool_calls"] == 1
    assert turn["model_calls"] == (3 if mid_stream else 2)
    assert turn["fallback_used"] is fallback
    assert turn["mid_stream_retry"] is mid_stream
    check = next(span.attributes for span in custom if span.name == "response.check")
    assert check["warnings"] == 2
    assert check["warning_types"] == ("UNVERIFIED_CLAIM", "UNVERIFIED_AMOUNT")


async def test_contextBuild_recordsCounts(traces, turn_env, monkeypatch, respx_mock):
    await traced_turn(turn_env, monkeypatch, respx_mock)
    builds = [span.attributes for span in traces.get_finished_spans() if span.name == "context.build"]
    assert builds
    for attrs in builds:
        assert type(attrs["history_messages"]) is int
        assert attrs["history_messages"] == 1
        assert attrs["summary_used"] is True
        assert type(attrs["context_tokens_est"]) is int
        assert attrs["context_tokens_est"] > 0


async def test_contextCompact_recordsTokensBeforeAfter(traces, turn_env, monkeypatch):
    principal, cid, _, _ = turn_env
    rows = [
        {"seq": i, "turn_id": i, "kind": "USER", "content": {"text": "x" * 1000 if i < 3 else "hi"}}
        for i in range(1, 6)
    ]
    load = AsyncMock(return_value=(None, rows))

    async def save(conversation_id, cutoff, content):
        load.return_value = ({"content": content}, [row for row in rows if row["seq"] > cutoff])

    async def summarize(messages, info):
        return ModelResponse(parts=[TextPart("Tóm tắt")])

    async def respond(messages, info):
        yield "OK"

    settings = o.get_settings().model_copy(update={"context_window_tokens": 500, "output_reserved_tokens": 0})
    monkeypatch.setattr(o, "get_settings", lambda: settings)
    monkeypatch.setattr(compaction, "get_settings", o.get_settings)
    monkeypatch.setattr(o, "load_prompt", lambda role: "")
    monkeypatch.setattr(o, "build_context", builder.build_context)
    monkeypatch.setattr(o, "compact_if_needed", compaction.compact_if_needed)
    monkeypatch.setattr(builder, "load_context", load)
    monkeypatch.setattr(compaction, "load_context", load)
    monkeypatch.setattr(compaction, "save_summary", save)
    monkeypatch.setattr(o, "build_model", lambda *args: FunctionModel(function=summarize, stream_function=respond))
    monkeypatch.setattr(o, "build_agent", lambda role, model, **kw: Agent(model))

    request = SendMessageRequest(command_id=uuid4(), text="Xin chào")
    events = [event async for event in await o.run_turn(conversation_id=cid, request=request, principal=principal)]
    assert events[-1].type == "turn.completed"
    attrs = next(span.attributes for span in traces.get_finished_spans() if span.name == "context.compact")
    assert attrs["compacted"] is True
    assert attrs["tokens_after"] < attrs["tokens_before"] == attrs["context_tokens_est"]


async def test_backendHttp_recordsRouteTemplate_notUrl(traces, respx_mock, monkeypatch):
    showtime_id = uuid4()
    url = f"http://backend/showtimes/{showtime_id}/availability?query={SECRET}"
    route = respx_mock.get(url).mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(200, json={"private": SECRET}),
        ]
    )
    monkeypatch.setattr("vingo_agent.clients.backend.asyncio.sleep", AsyncMock())
    client = BackendClient(Settings(backend_url="http://backend"), TOKEN)
    try:
        await client.read("getAvailability", path={"showtime_id": showtime_id}, query={"query": SECRET})
    finally:
        await client.aclose()
    assert route.call_count == 2
    spans = [span.attributes for span in traces.get_finished_spans() if span.name == "backend.http"]
    assert [attrs["retry_count"] for attrs in spans] == [0, 1]
    assert [attrs["http.status_code"] for attrs in spans] == [503, 200]
    for attrs in spans:
        assert attrs["http.route"] == "/showtimes/{showtime_id}/availability"
        assert attrs["http.method"] == "GET"
        assert str(showtime_id) not in repr(attrs)
        assert SECRET not in repr(attrs)


POSTER_URL = "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcT8OeEs9Zj2JvkVXoJeiVxhW6MyTyT3nsuNkw31kM52sg&s=10"
WEB_EVENT = {
    "category": "FOOTBALL",
    "title": "Việt Nam vs Thái Lan",
    "home_team": "Việt Nam",
    "away_team": "Thái Lan",
    "league": "Giao Hữu",
    "round": "Vòng Giao Hữu",
    "seat_layout_id": "01a23078-48f7-7588-98cb-25bc4efd08c8",
    "max_tickets_per_order": 6,
    "poster_mobile_url": POSTER_URL,
    "poster_desktop_url": POSTER_URL,
}


@pytest.mark.parametrize(
    "kind,draft,context",
    [
        ("event", WEB_EVENT, "Admin đã gửi form tạo sự kiện. Gọi propose_create_event không tham số."),
        (
            "event",
            WEB_EVENT | {"description": None, "league": None, "round": None},
            "Admin đã gửi form tạo sự kiện. Gọi propose_create_event không tham số.",
        ),
        (
            "showtime",
            {
                "event_id": str(uuid4()),
                "sale_opens_at": "2030-12-07T02:00:00Z",
                "sale_closes_at": "2030-12-12T10:00:00Z",
                "starts_at": "2030-12-12T12:00:00Z",
                "ends_at": "2030-12-12T14:00:00Z",
            },
            "Admin đã gửi form tạo suất. Gọi propose_create_showtime không tham số.",
        ),
        (
            "pricing",
            {"event_id": str(uuid4()), "tiers": [], "zones": []},
            "Admin đã gửi form cấu hình giá sự kiện. Gọi propose_event_pricing với event_id.",
        ),
        (
            "venue",
            {
                "name": "Sân mới",
                "address": "123 Đường A",
                "city": "Pleiku",
                "layout_name": "Sơ đồ",
                "layout_type": "FOOTBALL",
            },
            "Admin đã điền form tạo sân mới.",
        ),
        (None, None, None),
    ],
)
async def test_sendMessage_passesDraftToTurn_withContextAndTrace(traces, turn_env, monkeypatch, kind, draft, context):
    from vingo_agent.api import routes
    from vingo_agent.api.app import create_app

    principal, cid, _, mocks = turn_env
    mocks["get_conversation"].return_value["role"] = "ADMIN"
    monkeypatch.setenv("AGENT_ADMIN_WORKFLOWS_ENABLED", "true")
    route_call = AsyncMock(wraps=o.run_turn)
    monkeypatch.setattr(routes, "run_turn", route_call)

    received = []

    async def inspect_draft(ctx: RunContext[TurnDeps]):
        if kind:
            received.append(getattr(ctx.deps, f"{kind}_draft"))
        return "ok"

    prompts = []

    async def respond(messages, info):
        if any(p.part_kind == "tool-return" for m in messages for p in m.parts):
            yield "Mình đã nhận tin nhắn."
        else:
            prompts.extend(p.content for m in messages for p in m.parts if p.part_kind == "user-prompt")
            yield {0: DeltaToolCall(name="inspect_draft", json_args="{}", tool_call_id="call1")}

    model = FunctionModel(stream_function=respond)
    monkeypatch.setattr(o, "build_model", lambda *a: model)
    monkeypatch.setattr(
        o, "build_agent", lambda role, model, **kw: Agent(model, deps_type=TurnDeps, tools=[inspect_draft])
    )
    body = {"command_id": str(uuid4()), "text": "Tạo sự kiện Việt Nam vs Thái Lan"}
    if kind:
        body[f"{kind}_draft"] = draft
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://agent") as client:
        response = await client.post(
            f"/internal/v1/conversations/{cid}/messages", json=body, headers=agent_headers(principal.user_id, "ADMIN")
        )

    assert response.status_code == 200
    assert "event: turn.completed" in response.text
    parsed = route_call.await_args.kwargs["request"]
    assert isinstance(parsed, SendMessageRequest)
    if kind:
        parsed_draft = getattr(parsed, f"{kind}_draft")
        assert parsed_draft is not None
        assert received == [parsed_draft]
        dumped = parsed_draft.model_dump(mode="json")
        assert {key: dumped[key] for key in draft} == draft
        assert context in prompts
    else:
        assert not any(isinstance(prompt, str) and "Admin đã" in prompt for prompt in prompts)
    root = next(span for span in traces.get_finished_spans() if span.name == "chat.turn")
    assert root.attributes.get("chat.form_draft") == kind
    if kind == "event":
        assert POSTER_URL not in repr(dict(root.attributes))
