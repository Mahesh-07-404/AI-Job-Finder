"""OpenTelemetry tracing with a safe disabled mode and bounded export."""

import os
from collections.abc import Iterator, MutableMapping
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from typing import Any

from opentelemetry import context as otel_context
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace import NoOpTracerProvider, SpanKind, Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from requests import Session

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.models import ErrorCategory
from sdk.observability.redaction import safe_telemetry_attributes

_LOCK = Lock()
_CONFIG = ObservabilityConfig()
_PROVIDER: TracerProvider | None = None
_ACTIVE = False
_PID = os.getpid()
_LAST_ERROR: str | None = None
_EXPORTER_CONFIGURED = False
_W3C = TraceContextTextMapPropagator()
_NOOP = NoOpTracerProvider()


@dataclass(frozen=True, slots=True)
class TracingState:
    enabled: bool
    exporter_configured: bool
    sample_rate: float
    status: str
    last_error: str | None = None


def _endpoint(value: str) -> str:
    base = value.rstrip("/")
    return base if base.endswith("/v1/traces") else f"{base}/v1/traces"


def configure_tracing(
    config: ObservabilityConfig,
    *,
    span_exporter: SpanExporter | None = None,
    force: bool = False,
) -> TracingState:
    """Create a process-specific provider. Failures degrade tracing only."""
    global _CONFIG, _PROVIDER, _ACTIVE, _PID, _LAST_ERROR, _EXPORTER_CONFIGURED
    with _LOCK:
        if (
            _ACTIVE
            and _CONFIG == config
            and not force
            and span_exporter is None
            and _PID == os.getpid()
        ):
            return tracing_state()
        if _PROVIDER is not None and _PID == os.getpid():
            try:
                _PROVIDER.shutdown()
            except Exception:
                pass
        _CONFIG, _PROVIDER, _ACTIVE = config, None, False
        _EXPORTER_CONFIGURED, _LAST_ERROR = False, None
        if not config.effective_tracing_enabled:
            return tracing_state()
        try:
            exporter = span_exporter
            if exporter is None and config.otel_endpoint:
                session = Session()
                session.trust_env = False
                session.max_redirects = 0
                exporter = OTLPSpanExporter(
                    endpoint=_endpoint(config.otel_endpoint),
                    timeout=3,
                    session=session,
                    headers={"Content-Type": "application/x-protobuf"},
                )
            provider = TracerProvider(
                resource=Resource(
                    {
                        "service.name": config.service_name,
                        "service.version": config.service_version,
                        "deployment.environment": config.environment,
                    }
                ),
                sampler=ParentBased(
                    root=TraceIdRatioBased(config.otel_trace_sample_rate)
                ),
            )
            if exporter is not None:
                provider.add_span_processor(
                    BatchSpanProcessor(
                        exporter,
                        max_queue_size=2048,
                        schedule_delay_millis=1000,
                        max_export_batch_size=512,
                        export_timeout_millis=3000,
                    )
                )
        except Exception as error:
            _ACTIVE = False
            _LAST_ERROR = type(error).__name__
            return TracingState(
                enabled=False,
                exporter_configured=False,
                sample_rate=config.otel_trace_sample_rate,
                status="initialization_failed",
                last_error=_LAST_ERROR,
            )
        _PROVIDER, _ACTIVE, _PID, _LAST_ERROR = provider, True, os.getpid(), None
        _EXPORTER_CONFIGURED = exporter is not None
        return TracingState(
            enabled=True,
            exporter_configured=exporter is not None,
            sample_rate=config.otel_trace_sample_rate,
            status="active" if exporter is not None else "in_memory",
        )


def ensure_process_tracing() -> TracingState:
    """Reinitialize in a forked worker before it creates its first span."""
    if _CONFIG.effective_tracing_enabled and (not _ACTIVE or _PID != os.getpid()):
        return configure_tracing(_CONFIG, force=True)
    return tracing_state()


def shutdown_tracing() -> None:
    global _ACTIVE, _PROVIDER
    with _LOCK:
        if not _ACTIVE or _PROVIDER is None:
            return
        try:
            _PROVIDER.shutdown()
        except Exception:
            pass
        finally:
            _ACTIVE = False
            _PROVIDER = None


def tracing_state() -> TracingState:
    return TracingState(
        enabled=_ACTIVE,
        exporter_configured=_ACTIVE and _EXPORTER_CONFIGURED,
        sample_rate=_CONFIG.otel_trace_sample_rate,
        status=("active" if _EXPORTER_CONFIGURED else "in_memory")
        if _ACTIVE
        else ("initialization_failed" if _LAST_ERROR else "disabled"),
        last_error=_LAST_ERROR,
    )


def get_tracer(name: str = "hiring-intelligence") -> trace.Tracer:
    return (_PROVIDER if _ACTIVE and _PROVIDER is not None else _NOOP).get_tracer(name)


@contextmanager
def span(
    name: str,
    *,
    attributes: MutableMapping[str, object] | None = None,
    kind: SpanKind = SpanKind.INTERNAL,
    component: str = "application",
) -> Iterator[trace.Span]:
    """Create a child span and record only allowlisted, redacted attributes."""
    safe = safe_telemetry_attributes(attributes)
    with get_tracer(component).start_as_current_span(
        name,
        kind=kind,
        attributes=safe,
        record_exception=False,
        set_status_on_exception=False,
    ) as current:
        try:
            yield current
        except BaseException as error:
            from sdk.observability.errors import classify_exception

            record_error_on_span(classify_exception(error, component=component))
            raise


def set_span_error(current: trace.Span, observation: Any) -> None:
    if not current.is_recording():
        return
    current.set_attributes(
        safe_telemetry_attributes(
            {
                "error.code": observation.code,
                "error.category": observation.category.value,
                "retryable": observation.retryable,
                "component": observation.component,
            }
        )
    )
    category = observation.category
    if not isinstance(category, ErrorCategory):
        category = ErrorCategory.UNEXPECTED
    current.set_status(Status(StatusCode.ERROR, observation.message))


def record_error_on_span(
    observation: Any,
) -> None:
    set_span_error(trace.get_current_span(), observation)


def start_child_span(
    name: str,
    *,
    attributes: MutableMapping[str, object] | None = None,
    kind: SpanKind = SpanKind.CLIENT,
    component: str = "application",
) -> trace.Span | None:
    """Start a child span for callback-based instrumentation.

    Returns ``None`` when tracing is disabled so callers can avoid retaining
    objects on hot paths.
    """
    if not _ACTIVE:
        return None
    return get_tracer(component).start_span(
        name,
        kind=kind,
        attributes=safe_telemetry_attributes(attributes),
        record_exception=False,
        set_status_on_exception=False,
    )


def end_span(current: trace.Span | None, observation: Any = None) -> None:
    if current is None:
        return
    if observation is not None:
        set_span_error(current, observation)
    current.end()


def carrier_headers() -> dict[str, str]:
    """Return W3C trace headers for an outbound broker or HTTP message."""
    carrier: dict[str, str] = {}
    inject_trace_context(carrier)
    return carrier


def current_trace_ids() -> tuple[str | None, str | None]:
    span_context = trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return None, None
    return (
        format(span_context.trace_id, "032x"),
        format(span_context.span_id, "016x"),
    )


def inject_trace_context(carrier: MutableMapping[str, str]) -> None:
    if _ACTIVE:
        _W3C.inject(carrier)


def extract_trace_context(carrier: MutableMapping[str, str]) -> otel_context.Context:
    parent = carrier.get("traceparent", "")
    return _W3C.extract({"traceparent": parent} if len(parent) == 55 else {})


@contextmanager
def traced_context(carrier: MutableMapping[str, str]) -> Iterator[None]:
    token = otel_context.attach(extract_trace_context(carrier))
    try:
        yield
    finally:
        otel_context.detach(token)
