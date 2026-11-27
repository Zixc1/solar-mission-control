"""Optional OpenTelemetry tracing bridge (clean no-op when opentelemetry absent)."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

try:
    from opentelemetry import trace as otel_trace  # type: ignore[import-not-found]
    HAS_OTEL = True
except ImportError:
    otel_trace = None
    HAS_OTEL = False


@contextmanager
def start_span(name: str, **attributes: Any) -> Iterator[Any]:
    if HAS_OTEL and otel_trace is not None:
        tracer = otel_trace.get_tracer("solar_mission_control")
        with tracer.start_as_current_span(name) as span:
            for k, v in attributes.items():
                span.set_attribute(k, str(v))
            yield span
    else:
        yield None
