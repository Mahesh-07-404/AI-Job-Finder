"""Composition-root helpers that translate trusted settings into the SDK snapshot."""

from apps.config import SERVICE, VERSION, Settings
from sdk.observability.configuration import (
    ObservabilityConfig,
    configure_runtime,
    reset_runtime_config,
    runtime_config,
)
from sdk.observability.logger import configure_logging, flush_logging, get_logger
from sdk.observability.metrics import configure_metrics, get_metrics
from sdk.observability.tracing import (
    configure_tracing,
    shutdown_tracing,
    tracing_state,
)


def build_config(settings: Settings, component: str) -> ObservabilityConfig:
    """Create an immutable, credential-free snapshot for one process component."""
    obs = settings.observability
    endpoint = obs.otel_exporter_otlp_endpoint
    return ObservabilityConfig(
        enabled=obs.enabled,
        service_name=obs.otel_service_name or SERVICE,
        service_version=VERSION,
        environment=settings.app_env,
        component=component,
        log_level=settings.log_level,
        log_format=settings.logging.format,
        redaction_enabled=obs.log_redaction_enabled,
        metrics_enabled=obs.metrics_enabled,
        metrics_path=obs.metrics_path,
        metrics_token=obs.metrics_token.get_secret_value(),
        metrics_multiprocess_dir=obs.metrics_multiprocess_dir,
        metrics_worker_host=obs.metrics_worker_host,
        metrics_worker_port=obs.metrics_worker_port,
        tracing_enabled=obs.tracing_enabled,
        otel_endpoint=str(endpoint).rstrip("/") if endpoint is not None else None,
        otel_trace_sample_rate=obs.otel_trace_sample_rate,
        otel_export_allowed=obs.otel_export_allowed,
        audit_enabled=obs.audit_log_enabled,
        monitoring_enabled=obs.monitoring_enabled,
        log_retention_days=obs.log_retention_days,
        metrics_retention_days=obs.metrics_retention_days,
        trace_retention_days=obs.trace_retention_days,
        audit_retention_days=obs.audit_retention_days,
    )


def setup(settings: Settings, component: str) -> ObservabilityConfig:
    """Configure logging, metrics, tracing and the process-local snapshot.

    Structured redacted logging is configured even when optional telemetry is
    disabled: redaction is not an opt-out. Metrics and tracing honour the
    enabled switches. Failures degrade telemetry, never the application.
    """
    config = build_config(settings, component)
    configure_runtime(config)
    configure_logging(config)
    configure_metrics(config)
    configure_tracing(config)
    return config


def install(settings: Settings, component: str) -> ObservabilityConfig:
    """Backward-compatible alias for composition roots."""
    return setup(settings, component)


def stop() -> None:
    shutdown_tracing()
    flush_logging()


def snapshot() -> dict[str, object]:
    config = runtime_config()
    metrics = get_metrics()
    tracing = tracing_state()
    return {
        **config.summary(),
        "metrics_registry_enabled": metrics.enabled,
        "tracing_status": tracing.status,
        "tracing_last_error": tracing.last_error,
    }


def log(component: str) -> object:
    return get_logger(component)


__all__ = [
    "build_config",
    "install",
    "log",
    "reset_runtime_config",
    "setup",
    "snapshot",
    "stop",
]
