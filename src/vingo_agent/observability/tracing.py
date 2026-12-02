"""Trace theo mục 9; nội dung và lỗi thô không được xuất ra ngoài."""

import json
import logging
from contextlib import contextmanager
from urllib.parse import urlsplit

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from opentelemetry.trace import Status, StatusCode
from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings

from vingo_agent.config import get_settings

ALLOWED_ATTRIBUTES = frozenset(
    {
        "turn_id",
        "action_id",
        "request_id",
        "role",
        "operation",
        "outcome",
        "error_code",
        "session.id",
        "chat.form_draft",
        "openinference.span.kind",
        "tool_calls",
        "model_calls",
        "fallback_used",
        "mid_stream_retry",
        "history_messages",
        "summary_used",
        "context_tokens_est",
        "compacted",
        "tokens_before",
        "tokens_after",
        "http.method",
        "http.route",
        "http.status_code",
        "retry_count",
        "warnings",
        "warning_types",
    }
)
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
MAX_CONTENT_CHARS = 20_000
_provider = TracerProvider()
_content_enabled = False


def include_content(settings) -> bool:
    """Cờ dev OTEL_INCLUDE_CONTENT chỉ có hiệu lực khi trace gửi về localhost."""
    if not settings.otel_include_content:
        return False
    if urlsplit(settings.otel_exporter_endpoint).hostname in LOCAL_HOSTS:
        return True
    logging.getLogger(__name__).warning("OTEL_INCLUDE_CONTENT bị bỏ qua: endpoint không phải localhost")
    return False


class FilteringExporter(SpanExporter):
    """Bọc mọi exporter để loại exception event và status description."""

    def __init__(self, exporter):
        self.exporter = exporter

    def export(self, spans):
        safe = [
            ReadableSpan(
                name=s.name,
                context=s.context,
                parent=s.parent,
                resource=s.resource,
                attributes=s.attributes,
                events=[e for e in s.events if e.name != "exception"],
                links=s.links,
                kind=s.kind,
                status=Status(s.status.status_code),
                start_time=s.start_time,
                end_time=s.end_time,
                instrumentation_scope=s.instrumentation_scope,
            )
            for s in spans
        ]
        return self.exporter.export(safe)

    def shutdown(self):
        return self.exporter.shutdown()

    def force_flush(self, timeout_millis=30000):
        return self.exporter.force_flush(timeout_millis)


def _content_value(value):
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        text, mime = value, "text/plain"
    else:
        text, mime = json.dumps(value, ensure_ascii=False, default=str), "application/json"
    if len(text) > MAX_CONTENT_CHARS:
        text, mime = text[:MAX_CONTENT_CHARS] + "…[cắt bớt]", "text/plain"
    return text, mime


def set_content(current, *, input=None, output=None):
    """Ghi input/output lên span tự tạo; chỉ chạy khi cờ dev OTEL_INCLUDE_CONTENT có hiệu lực."""
    if not _content_enabled:
        return
    for key, value in (("input", input), ("output", output)):
        if value is None or value == "":
            continue
        text, mime = _content_value(value)
        current.set_attribute(f"{key}.value", text)
        current.set_attribute(f"{key}.mime_type", mime)


def configure_tracing():
    global _provider, _content_enabled
    settings = get_settings()
    _content_enabled = include_content(settings)
    _provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": "vingo-agent",
                "openinference.project.name": settings.otel_project_name,
            }
        )
    )
    if endpoint := settings.otel_exporter_endpoint.rstrip("/"):
        headers = {"Authorization": f"Bearer {settings.phoenix_api_key}"} if settings.phoenix_api_key else {}
        _provider.add_span_processor(
            BatchSpanProcessor(FilteringExporter(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces", headers=headers)))
        )
    Agent.instrument_all(
        InstrumentationSettings(
            tracer_provider=_provider,
            include_content=_content_enabled,
            include_binary_content=False,
        )
    )
    return _provider


@contextmanager
def span(name, *, kind="UNKNOWN", **attrs):
    attrs["openinference.span.kind"] = kind if kind in ("CHAIN", "TOOL", "GUARDRAIL", "UNKNOWN") else "UNKNOWN"
    with _provider.get_tracer("vingo-agent").start_as_current_span(
        name,
        attributes={k: v for k, v in attrs.items() if k in ALLOWED_ATTRIBUTES},
        record_exception=False,
        set_status_on_exception=False,
    ) as current:
        try:
            yield current
        except BaseException as exc:
            current.set_attribute("error_code", type(exc).__name__)
            current.set_status(StatusCode.ERROR)
            raise
