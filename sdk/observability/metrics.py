"""Bounded Prometheus metrics shared by the API, workers and CLI."""

import os
import re
from threading import Lock
from typing import Any, cast

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_client import values as prometheus_values

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.models import ErrorCategory

_HTTP_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)
_DB_BUCKETS = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)
_TASK_BUCKETS = (0.01, 0.05, 0.1, 0.5, 1, 5, 15, 30, 60, 120, 300)
_QUEUE_BUCKETS = (0.01, 0.1, 0.5, 1, 5, 15, 30, 60, 300, 900, 3600)
_BUDGET_BUCKETS = (1, 5, 10, 25, 50, 100, 250, 500, 1000, 5000, 20000)
_COST_BUCKETS = (0.0001, 0.001, 0.01, 0.05, 0.1, 0.5, 1, 5, 25)
_ROUTE = re.compile(r"^/[A-Za-z0-9_{}./:-]{0,120}$")
_NAME = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
_PROVIDER = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_COMPONENTS = frozenset(
    {
        "api",
        "cli",
        "worker",
        "workflow",
        "database",
        "storage",
        "provider",
        "security",
        "telemetry",
    }
)
_OPERATIONS = frozenset(
    {
        "select",
        "insert",
        "update",
        "delete",
        "begin",
        "commit",
        "rollback",
        "set",
        "other",
    }
)
_STORAGE_OPERATIONS = frozenset({"store", "read", "delete", "sign", "probe", "other"})
_TASK_STATUSES = frozenset(
    {"success", "failure", "cancelled", "timeout", "retry", "skipped"}
)
_CREATED_LOCK = Lock()
_CREATED: dict[CollectorRegistry, dict[tuple[str, tuple[str, ...]], Any]] = {}


def _bounded(
    value: object,
    *,
    allowed: frozenset[str] | None = None,
    pattern: re.Pattern[str] | None = None,
    fallback: str = "other",
) -> str:
    candidate = str(value)
    if allowed is not None:
        return candidate if candidate in allowed else fallback
    if pattern is not None:
        return candidate if pattern.fullmatch(candidate) else fallback
    return candidate if len(candidate) <= 64 else fallback


def _route(value: object) -> str:
    return _bounded(value, pattern=_ROUTE, fallback="unmatched")


def _status_class(code: int) -> str:
    return f"{max(1, min(5, code // 100))}xx"


class _NullMetric:
    def labels(self, *args: object, **kwargs: object) -> "_NullMetric":
        return self

    def inc(self, amount: float = 1.0) -> None:
        return None

    def dec(self, amount: float = 1.0) -> None:
        return None

    def set(self, value: float) -> None:
        return None

    def observe(self, value: float) -> None:
        return None


class Metrics:
    """A small, explicit metric factory with registry-level deduplication."""

    def __init__(
        self,
        *,
        enabled: bool,
        registry: CollectorRegistry | None = None,
        multiprocess: bool = False,
    ) -> None:
        self.enabled = enabled
        self.registry = registry or REGISTRY
        self.multiprocess = multiprocess
        self._local: dict[tuple[str, tuple[str, ...]], Any] = {}

    def _metric(
        self,
        kind: str,
        name: str,
        documentation: str,
        labels: tuple[str, ...],
        *,
        buckets: tuple[float, ...] | None = None,
        multiprocess_mode: str = "livesum",
    ) -> Any:
        if not self.enabled:
            return _NullMetric()
        key = (name, labels)
        with _CREATED_LOCK:
            registry_cache = _CREATED.setdefault(self.registry, {})
            existing = registry_cache.get(key)
            if existing is not None:
                return existing
            if kind == "counter":
                metric: Any = Counter(
                    name, documentation, labels, registry=self.registry
                )
            elif kind == "gauge":
                metric = Gauge(
                    name,
                    documentation,
                    labels,
                    registry=self.registry,
                    multiprocess_mode=cast(Any, multiprocess_mode),
                )
            else:
                metric = Histogram(
                    name,
                    documentation,
                    labels,
                    buckets=buckets or _HTTP_BUCKETS,
                    registry=self.registry,
                )
            registry_cache[key] = metric
            return metric

    def counter(
        self, name: str, documentation: str, labels: tuple[str, ...] = ()
    ) -> Any:
        return self._metric("counter", name, documentation, labels)

    def gauge(
        self,
        name: str,
        documentation: str,
        labels: tuple[str, ...] = (),
        *,
        multiprocess_mode: str = "livesum",
    ) -> Any:
        return self._metric(
            "gauge",
            name,
            documentation,
            labels,
            multiprocess_mode=multiprocess_mode,
        )

    def histogram(
        self,
        name: str,
        documentation: str,
        labels: tuple[str, ...] = (),
        *,
        buckets: tuple[float, ...] = _HTTP_BUCKETS,
    ) -> Any:
        return self._metric("histogram", name, documentation, labels, buckets=buckets)

    # HTTP ---------------------------------------------------------------
    def http_request(
        self, method: str, route: str, status_code: int, duration_seconds: float
    ) -> None:
        labels = (
            _bounded(method.upper(), allowed=_METHODS, fallback="OTHER"),
            _route(route),
            _status_class(status_code),
        )
        self.counter(
            "http_requests_total",
            "HTTP requests handled by the application.",
            ("method", "route", "status_class"),
        ).labels(*labels).inc()
        self.histogram(
            "http_request_duration_seconds",
            "HTTP request duration in seconds.",
            ("method", "route", "status_class"),
            buckets=_HTTP_BUCKETS,
        ).labels(*labels).observe(max(0.0, duration_seconds))

    def http_in_progress(self, method: str, route: str, delta: float) -> None:
        labels = (
            _bounded(method.upper(), allowed=_METHODS, fallback="OTHER"),
            _route(route),
        )
        gauge = self.gauge(
            "http_requests_in_progress",
            "HTTP requests currently being handled.",
            ("method", "route"),
            multiprocess_mode="livesum",
        ).labels(*labels)
        gauge.inc() if delta > 0 else gauge.dec(abs(delta))

    # Errors -------------------------------------------------------------
    def application_error(
        self, *, component: str, category: str, retryable: bool
    ) -> None:
        safe_category = _bounded(
            category,
            allowed=frozenset(item.value for item in ErrorCategory),
            fallback="unexpected",
        )
        self.counter(
            "application_errors_total",
            "Classified application errors.",
            ("component", "category", "retryable"),
        ).labels(
            _bounded(component, allowed=_COMPONENTS, fallback="other"),
            safe_category,
            str(bool(retryable)).lower(),
        ).inc()

    # Workflow -----------------------------------------------------------
    def workflow_terminal(
        self,
        workflow: str,
        status: str,
        duration_seconds: float,
        error_category: str = "none",
    ) -> None:
        workflow_label = _bounded(workflow, pattern=_NAME)
        status_label = _bounded(
            status,
            allowed=frozenset(
                {"completed", "partial", "failed", "cancelled", "timed_out"}
            ),
        )
        self.counter(
            "workflow_runs_total",
            "Terminal workflow runs.",
            ("workflow", "status"),
        ).labels(workflow_label, status_label).inc()
        self.histogram(
            "workflow_duration_seconds",
            "Workflow duration from creation to terminal state.",
            ("workflow", "status"),
            buckets=_TASK_BUCKETS,
        ).labels(workflow_label, status_label).observe(max(0.0, duration_seconds))
        if status_label in {"failed", "partial", "timed_out"}:
            self.workflow_failure(workflow_label, error_category)

    def workflow_failure(self, workflow: str, error_category: str) -> None:
        self.counter(
            "workflow_failures_total",
            "Terminal workflow failures.",
            ("workflow", "error_category"),
        ).labels(
            _bounded(workflow, pattern=_NAME),
            _bounded(
                error_category,
                allowed=frozenset(item.value for item in ErrorCategory) | {"none"},
                fallback="unexpected",
            ),
        ).inc()

    def workflow_active(self, workflow: str, value: int) -> None:
        self.gauge(
            "workflow_active_runs",
            "Workflow runs currently active, refreshed from durable state.",
            ("workflow",),
            multiprocess_mode="livesum",
        ).labels(_bounded(workflow, pattern=_NAME)).set(max(0, value))

    def budget_exhaustion(self, workflow: str) -> None:
        self.counter(
            "budget_exhaustions_total",
            "Workflow executions stopped by a budget limit.",
            ("workflow",),
        ).labels(_bounded(workflow, pattern=_NAME)).inc()

    # Tasks --------------------------------------------------------------
    def job_source_request(self, source: str) -> None:
        self.counter(
            "job_source_requests_total", "Job retrieval requests.", ("source",)
        ).labels(_bounded(source, allowed=frozenset({"ats", "official"}))).inc()

    def job_duplicate(self) -> None:
        self.counter(
            "job_duplicate_observations_total", "Repeated vacancy observations."
        ).inc()

    def job_stage(self, stage: str, outcome: str, duration: float) -> None:
        stages = frozenset(
            {"resolution", "extraction", "normalization", "company", "total"}
        )
        outcomes = frozenset(
            {
                "public_api",
                "user_content_required",
                "requires_assessment",
                "complete",
                "partial",
                "unavailable",
                "confirmed",
                "ambiguous",
                "conflicting",
                "not_found",
                "unverified",
            }
        )
        labels = (_bounded(stage, allowed=stages), _bounded(outcome, allowed=outcomes))
        self.histogram(
            "job_analysis_stage_duration_seconds",
            "Job intelligence stage duration and outcomes.",
            ("stage", "outcome"),
            buckets=_TASK_BUCKETS,
        ).labels(*labels).observe(duration)

    def task_execution(
        self, task: str, status: str, duration_seconds: float | None = None
    ) -> None:
        task_label = _bounded(task, pattern=_NAME)
        status_label = _bounded(status, allowed=_TASK_STATUSES)
        self.counter(
            "task_executions_total",
            "Task execution observations.",
            ("task", "status"),
        ).labels(task_label, status_label).inc()
        if duration_seconds is not None:
            self.histogram(
                "task_execution_duration_seconds",
                "Task execution duration in seconds.",
                ("task",),
                buckets=_TASK_BUCKETS,
            ).labels(task_label).observe(max(0.0, duration_seconds))

    def task_queue_wait(self, task: str, seconds: float) -> None:
        self.histogram(
            "task_queue_wait_seconds",
            "Time between durable queueing and task claim.",
            ("task",),
            buckets=_QUEUE_BUCKETS,
        ).labels(_bounded(task, pattern=_NAME)).observe(max(0.0, seconds))

    def task_retry(self, task: str) -> None:
        self.counter(
            "task_retries_total",
            "Task retries scheduled.",
            ("task",),
        ).labels(_bounded(task, pattern=_NAME)).inc()

    def task_timeout(self, task: str) -> None:
        self.counter(
            "task_timeouts_total",
            "Task timeouts.",
            ("task",),
        ).labels(_bounded(task, pattern=_NAME)).inc()

    def task_cancelled(self, task: str) -> None:
        self.counter(
            "task_cancellations_total",
            "Task cancellations.",
            ("task",),
        ).labels(_bounded(task, pattern=_NAME)).inc()

    def queue_depth(self, value: int) -> None:
        self.gauge(
            "workflow_queue_depth", "Queued workflow tasks, including future work."
        ).set(max(0, value))

    def failed_tasks(self, value: int) -> None:
        self.gauge("workflow_failed_tasks", "Durable failed-task records.").set(
            max(0, value)
        )

    def execution_recovery(self) -> None:
        self.counter(
            "execution_recoveries_total",
            "Expired task executions recovered by maintenance.",
        ).inc()

    def worker_available(self, available: bool) -> None:
        self.gauge(
            "worker_available",
            "Whether a worker heartbeat was observed recently.",
            multiprocess_mode="livesum",
        ).set(1 if available else 0)

    # Database -----------------------------------------------------------
    def database_operation(
        self, operation: str, duration_seconds: float, outcome: str
    ) -> None:
        operation_label = _bounded(
            operation,
            allowed=_OPERATIONS,
        )
        self.counter(
            "database_operations_total",
            "Database operations observed by the persistence adapter.",
            ("operation", "outcome"),
        ).labels(
            operation_label,
            _bounded(outcome, allowed=frozenset({"success", "error"})),
        ).inc()
        self.histogram(
            "database_operation_duration_seconds",
            "Database operation duration in seconds.",
            ("operation",),
            buckets=_DB_BUCKETS,
        ).labels(operation_label).observe(max(0.0, duration_seconds))

    def database_error(self, operation: str, category: str) -> None:
        self.counter(
            "database_errors_total",
            "Database errors by safe category.",
            ("operation", "category"),
        ).labels(
            _bounded(
                operation,
                allowed=_OPERATIONS,
            ),
            _bounded(
                category,
                allowed=frozenset(item.value for item in ErrorCategory),
                fallback="unexpected",
            ),
        ).inc()

    def database_pool(self, state: str, value: float) -> None:
        self.gauge(
            "database_pool_connections",
            "Observed database pool connection counts.",
            ("state",),
            multiprocess_mode="livesum",
        ).labels(
            _bounded(
                state,
                allowed=frozenset({"checked_out", "checked_in", "open", "overflow"}),
            )
        ).set(max(0.0, value))

    def database_rollback(self) -> None:
        self.counter(
            "database_transaction_rollbacks_total",
            "Database transaction rollbacks observed by instrumentation.",
        ).inc()

    # Storage ------------------------------------------------------------
    def storage_operation(
        self, operation: str, duration_seconds: float, outcome: str
    ) -> None:
        operation_label = _bounded(
            operation,
            allowed=frozenset({"store", "read", "delete", "sign", "probe", "other"}),
        )
        self.counter(
            "storage_operations_total",
            "Private storage operations observed by instrumentation.",
            ("operation", "outcome"),
        ).labels(
            operation_label,
            _bounded(outcome, allowed=frozenset({"success", "error"})),
        ).inc()
        self.histogram(
            "storage_operation_duration_seconds",
            "Private storage operation duration in seconds.",
            ("operation",),
            buckets=_DB_BUCKETS,
        ).labels(operation_label).observe(max(0.0, duration_seconds))

    def storage_error(self, operation: str) -> None:
        self.counter(
            "storage_errors_total",
            "Private storage errors.",
            ("operation",),
        ).labels(
            _bounded(
                operation,
                allowed=_STORAGE_OPERATIONS,
            )
        ).inc()

    # Provider usage -----------------------------------------------------
    def ai_usage(
        self,
        *,
        provider: str,
        model: str,
        requests: int,
        input_tokens: int | None,
        output_tokens: int | None,
        cached_tokens: int | None,
        duration_seconds: float | None,
        estimated_cost: float | None,
        reported_cost: float | None,
        success: bool,
        retries: int,
    ) -> None:
        provider_label = _bounded(provider, pattern=_PROVIDER, fallback="unknown")
        model_label = _bounded(model, pattern=_PROVIDER, fallback="unknown")
        outcome = "success" if success else "failure"
        self.counter(
            "ai_usage_requests_total",
            "AI provider requests observed.",
            ("provider", "model", "outcome"),
        ).labels(provider_label, model_label, outcome).inc(max(1, requests))
        for kind, value in (
            ("input", input_tokens),
            ("output", output_tokens),
            ("cached", cached_tokens),
        ):
            if value is not None:
                self.counter(
                    "ai_usage_tokens_total",
                    "AI tokens observed, where providers report them.",
                    ("provider", "model", "kind"),
                ).labels(provider_label, model_label, kind).inc(max(0, value))
        if duration_seconds is not None:
            self.histogram(
                "ai_usage_duration_seconds",
                "AI request duration in seconds.",
                ("provider", "model"),
                buckets=_TASK_BUCKETS,
            ).labels(provider_label, model_label).observe(max(0.0, duration_seconds))
        for kind, cost in (("estimated", estimated_cost), ("reported", reported_cost)):
            if cost is not None:
                self.histogram(
                    "ai_usage_cost_usd_observation",
                    "Observed AI cost distribution in USD; exact "
                    "accounting is durable.",
                    ("provider", "model", "cost_type"),
                    buckets=_COST_BUCKETS,
                ).labels(provider_label, model_label, kind).observe(max(0.0, cost))
        if retries:
            self.counter(
                "ai_usage_retries_total",
                "AI provider retries observed.",
                ("provider", "model"),
            ).labels(provider_label, model_label).inc(retries)

    def research_usage(
        self,
        *,
        provider: str,
        operation: str,
        requests: int,
        sources: int | None,
        duration_seconds: float | None,
        rate_limited: bool,
        cache_hit: bool | None,
        success: bool,
        estimated_cost: float | None,
    ) -> None:
        provider_label = _bounded(provider, pattern=_PROVIDER, fallback="unknown")
        operation_label = _bounded(
            operation,
            allowed=frozenset({"search", "content_retrieval", "verification"}),
        )
        outcome = "success" if success else "failure"
        self.counter(
            "research_provider_requests_total",
            "Future research provider requests observed.",
            ("provider", "operation", "outcome"),
        ).labels(provider_label, operation_label, outcome).inc(max(1, requests))
        if sources is not None:
            self.counter(
                "research_sources_retrieved_total",
                "Sources retrieved from research providers.",
                ("provider", "operation"),
            ).labels(provider_label, operation_label).inc(max(0, sources))
        if duration_seconds is not None:
            self.histogram(
                "research_provider_duration_seconds",
                "Research provider response duration in seconds.",
                ("provider", "operation"),
                buckets=_TASK_BUCKETS,
            ).labels(provider_label, operation_label).observe(
                max(0.0, duration_seconds)
            )
        if rate_limited:
            self.counter(
                "research_rate_limit_events_total",
                "Research provider rate limit events.",
                ("provider", "operation"),
            ).labels(provider_label, operation_label).inc()
        if cache_hit is not None:
            self.counter(
                "research_cache_events_total",
                "Research cache hits and misses.",
                ("provider", "operation", "result"),
            ).labels(
                provider_label,
                operation_label,
                "hit" if cache_hit else "miss",
            ).inc()
        if estimated_cost is not None:
            self.histogram(
                "research_provider_cost_usd_observation",
                "Observed research provider cost distribution in USD.",
                ("provider", "operation"),
                buckets=_COST_BUCKETS,
            ).labels(provider_label, operation_label).observe(max(0.0, estimated_cost))

    def verification_routes(
        self,
        *,
        published: int = 0,
        evidence_supported: int = 0,
        unsupported: int = 0,
        conflicting: int = 0,
        unknown_deliverability: int = 0,
        provider_failures: int = 0,
        not_found: int = 0,
    ) -> None:
        for outcome, value in (
            ("published", published),
            ("evidence_supported", evidence_supported),
            ("unsupported", unsupported),
            ("conflicting", conflicting),
            ("unknown_deliverability", unknown_deliverability),
            ("provider_failure", provider_failures),
            ("not_found", not_found),
        ):
            if value:
                self.counter(
                    "verification_routes_total",
                    "Verification route outcomes. Not-found is a truthful result.",
                    ("outcome",),
                ).labels(outcome).inc(value)

    def budget_observation(
        self,
        *,
        resource: str,
        allocated: float,
        consumed: float,
        utilization: float,
    ) -> None:
        resource_label = _bounded(
            resource,
            allowed=frozenset({"requests", "sources", "tokens", "duration", "cost"}),
        )
        self.histogram(
            "execution_budget_allocated",
            "Allocated per-run execution budget by resource.",
            ("resource",),
            buckets=_BUDGET_BUCKETS,
        ).labels(resource_label).observe(max(0.0, allocated))
        self.histogram(
            "execution_budget_consumed",
            "Consumed per-run execution budget by resource.",
            ("resource",),
            buckets=_BUDGET_BUCKETS,
        ).labels(resource_label).observe(max(0.0, consumed))
        self.histogram(
            "execution_budget_utilization_ratio",
            "Consumed fraction of the allocated execution budget.",
            ("resource",),
            buckets=(0.1, 0.25, 0.5, 0.75, 0.9, 0.95, 1.0),
        ).labels(resource_label).observe(max(0.0, min(utilization, 1.0)))

    def render(self) -> bytes:
        if not self.enabled:
            return b""
        return generate_latest(self.registry)


_LOCK = Lock()
_METRICS = Metrics(enabled=False)


def configure_metrics(
    config: ObservabilityConfig,
    *,
    registry: CollectorRegistry | None = None,
) -> Metrics:
    global _METRICS
    with _LOCK:
        enabled = config.effective_metrics_enabled
        if enabled and config.metrics_multiprocess_dir:
            os.environ["PROMETHEUS_MULTIPROC_DIR"] = config.metrics_multiprocess_dir
            prometheus_values.ValueClass = prometheus_values.MultiProcessValue()  # type: ignore[no-untyped-call]
        _METRICS = Metrics(
            enabled=enabled,
            registry=registry,
            multiprocess=bool(config.metrics_multiprocess_dir),
        )
        return _METRICS


def get_metrics() -> Metrics:
    return _METRICS


def reset_metrics() -> None:
    """Restore an inert metrics object. Intended for isolated tests."""
    global _METRICS
    with _LOCK:
        _METRICS = Metrics(enabled=False)


def metrics_content_type() -> str:
    return CONTENT_TYPE_LATEST
