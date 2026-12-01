"""Optional OpenTelemetry spans (off by default).

With OTEL_ENABLED=true and the `otel` extra installed (`uv sync --extra otel`), each LLM
call and each eval suite becomes a span exported over OTLP to OTEL_EXPORTER_OTLP_ENDPOINT
(Jaeger, Honeycomb, Grafana Tempo, or Langfuse's OTLP endpoint). Otherwise `span()` is a
no-op costing one attribute lookup, so instrumented code needs no feature flags.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

log = logging.getLogger(__name__)

_tracer: Any = None
_initialised = False


def _get_tracer() -> Any:
    global _tracer, _initialised
    if _initialised:
        return _tracer
    _initialised = True
    from citewise.core.config import get_settings

    s = get_settings()
    if not s.otel_enabled:
        return None
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        log.warning("OTEL_ENABLED is set but opentelemetry isn't installed: uv sync --extra otel")
        return None
    provider = TracerProvider(resource=Resource.create({"service.name": s.otel_service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer("citewise")
    return _tracer


def reset() -> None:
    """For tests: re-read settings on the next span."""
    global _tracer, _initialised
    _tracer, _initialised = None, False


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Any]:
    """A span carrying our trace_id/run_id as attributes (so logs and spans join)."""
    tracer = _get_tracer()
    if tracer is None:
        yield None
        return
    from citewise.core.logging import run_id_var, trace_id_var

    attrs = {k: v for k, v in attributes.items() if v is not None}
    attrs.setdefault("citewise.trace_id", trace_id_var.get() or "")
    if run_id_var.get() is not None:
        attrs.setdefault("citewise.run_id", run_id_var.get())
    with tracer.start_as_current_span(name, attributes=attrs) as sp:
        yield sp
