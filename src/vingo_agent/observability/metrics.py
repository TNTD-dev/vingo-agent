"""Metric của router, phân nhóm theo model lỗi và thời điểm fallback."""

from contextlib import contextmanager

from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.metrics import NoOpMeter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

from vingo_agent.config import get_settings

_COUNTER_NAME = "vingo.agent.model.fallbacks"
_noop_counter = NoOpMeter("vingo-agent").create_counter(_COUNTER_NAME)
_model_fallbacks = _noop_counter


@contextmanager
def exporting_metrics():
    global _model_fallbacks
    # Collector metric cấu hình riêng vì endpoint trace của Phoenix có thể chỉ nhận trace.
    endpoint = get_settings().otel_exporter_otlp_metrics_endpoint.strip()
    if not endpoint:
        yield
        return
    provider = MeterProvider(
        resource=Resource.create({"service.name": "vingo-agent"}),
        metric_readers=[PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=endpoint))],
        shutdown_on_exit=False,
    )
    _model_fallbacks = provider.get_meter("vingo-agent").create_counter(_COUNTER_NAME)
    try:
        yield
    finally:
        _model_fallbacks = _noop_counter
        provider.shutdown()


def record_model_fallback(model: str, reason: str) -> None:
    _model_fallbacks.add(1, {"model": model, "reason": reason})
