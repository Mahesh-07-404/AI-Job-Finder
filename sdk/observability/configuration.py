"""Immutable runtime configuration for the observability SDK."""

from dataclasses import dataclass, field, replace
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit

type LogFormat = Literal["text", "json"]


def _local_host(host: str) -> bool:
    return host.lower() in {"localhost", "127.0.0.1", "::1", "otel-collector"}


@dataclass(frozen=True, slots=True)
class ObservabilityConfig:
    """A safe, credential-free snapshot consumed by instrumentation adapters."""

    enabled: bool = False
    service_name: str = "hiring-intelligence"
    service_version: str = "0.0.0"
    environment: str = "development"
    component: str = "application"
    log_level: str = "INFO"
    log_format: LogFormat = "text"
    redaction_enabled: bool = True
    metrics_enabled: bool = False
    metrics_path: str = "/metrics"
    metrics_token: str = field(default="", repr=False)
    metrics_multiprocess_dir: str | None = None
    metrics_worker_host: str = "127.0.0.1"
    metrics_worker_port: int = 9101
    tracing_enabled: bool = False
    otel_endpoint: str | None = None
    otel_trace_sample_rate: float = 0.1
    otel_export_allowed: bool = False
    audit_enabled: bool = True
    monitoring_enabled: bool = False
    log_retention_days: int = 7
    metrics_retention_days: int = 15
    trace_retention_days: int = 7
    audit_retention_days: int = 365

    def __post_init__(self) -> None:
        if not self.redaction_enabled:
            raise ValueError("Secret redaction cannot be disabled.")
        if self.log_level.upper() not in {
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        }:
            raise ValueError("Unsupported log level.")
        if not 0.0 <= self.otel_trace_sample_rate <= 1.0:
            raise ValueError("Trace sampling must be between 0 and 1.")
        if not self.metrics_path.startswith("/") or "//" in self.metrics_path:
            raise ValueError("Metrics path must be absolute and normalized.")
        for label, days in (
            ("log", self.log_retention_days),
            ("metrics", self.metrics_retention_days),
            ("trace", self.trace_retention_days),
            ("audit", self.audit_retention_days),
        ):
            if not 1 <= days <= 3650:
                raise ValueError(f"{label} retention is outside its bound.")
        if self.metrics_token and len(self.metrics_token) < 16:
            raise ValueError("Metrics tokens require at least 16 characters.")
        if not 1 <= self.metrics_worker_port <= 65535:
            raise ValueError("Worker metrics port is outside its bound.")
        if self.metrics_worker_host not in {"127.0.0.1", "localhost", "0.0.0.0"}:
            raise ValueError("Worker metrics host must be explicit.")
        if self.otel_endpoint is not None:
            parsed = urlsplit(self.otel_endpoint)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("Invalid telemetry endpoint.")
            if not _local_host(parsed.hostname) and (
                not self.otel_export_allowed or parsed.scheme != "https"
            ):
                raise ValueError("External telemetry export is not permitted.")

    @property
    def effective_metrics_enabled(self) -> bool:
        return self.enabled and self.metrics_enabled

    @property
    def effective_tracing_enabled(self) -> bool:
        return self.enabled and self.tracing_enabled

    @property
    def exporter_configured(self) -> bool:
        return self.effective_tracing_enabled and bool(self.otel_endpoint)

    def with_component(self, component: str) -> "ObservabilityConfig":
        return replace(self, component=component)

    def summary(self) -> dict[str, object]:
        """Return a redacted view suitable for diagnostics and health payloads."""
        return {
            "enabled": self.enabled,
            "service": self.service_name,
            "service_version": self.service_version,
            "environment": self.environment,
            "component": self.component,
            "log_level": self.log_level.upper(),
            "log_format": self.log_format,
            "redaction_enabled": self.redaction_enabled,
            "metrics_enabled": self.effective_metrics_enabled,
            "metrics_path": self.metrics_path,
            "metrics_token": "configured" if self.metrics_token else "not configured",
            "multiprocess_metrics": bool(self.metrics_multiprocess_dir),
            "tracing_enabled": self.effective_tracing_enabled,
            "otel_endpoint": "configured" if self.otel_endpoint else "not configured",
            "otel_trace_sample_rate": self.otel_trace_sample_rate,
            "audit_enabled": self.audit_enabled,
            "monitoring_enabled": self.monitoring_enabled,
            "retention_days": {
                "logs": self.log_retention_days,
                "metrics": self.metrics_retention_days,
                "traces": self.trace_retention_days,
                "audit": self.audit_retention_days,
            },
        }


_LOCK = Lock()
_RUNTIME = ObservabilityConfig()


def configure_runtime(config: ObservabilityConfig) -> ObservabilityConfig:
    """Publish a process-local configuration snapshot used by adapters."""
    global _RUNTIME
    with _LOCK:
        _RUNTIME = config
    return _RUNTIME


def runtime_config() -> ObservabilityConfig:
    with _LOCK:
        return _RUNTIME


def reset_runtime_config() -> None:
    """Restore inert defaults. Intended for isolated tests."""
    global _RUNTIME
    with _LOCK:
        _RUNTIME = ObservabilityConfig()
