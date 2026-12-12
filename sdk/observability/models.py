"""Provider-independent observability contracts.

The models in this module are safe to import from the domain SDK. They do not
contain vendor client objects, credentials or raw provider payloads.
"""

from enum import StrEnum
from typing import Literal

from sdk.core.models.base import DomainModel
from sdk.core.validation import Count, Text, UtcTimestamp


class Component(StrEnum):
    API = "api"
    CLI = "cli"
    WORKER = "worker"
    WORKFLOW = "workflow"
    DATABASE = "database"
    STORAGE = "storage"
    PROVIDER = "provider"
    SECURITY = "security"
    TELEMETRY = "telemetry"


class ObservationStatus(StrEnum):
    STARTED = "started"
    SUCCESS = "success"
    COMPLETED = "completed"
    FAILED = "failure"
    PARTIAL = "partial"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    RETRY = "retry"
    SKIPPED = "skipped"
    UNKNOWN = "unknown"


class ErrorCategory(StrEnum):
    CONFIGURATION = "configuration"
    DATABASE_UNAVAILABLE = "database_unavailable"
    DATABASE_INTEGRITY = "database_integrity"
    WORKER_UNAVAILABLE = "worker_unavailable"
    WORKFLOW_FAILURE = "workflow_failure"
    TASK_TIMEOUT = "task_timeout"
    BUDGET_EXHAUSTION = "budget_exhaustion"
    POLICY_VIOLATION = "policy_violation"
    UNSUPPORTED_SOURCE = "unsupported_source"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_RATE_LIMIT = "provider_rate_limit"
    AUTHENTICATION = "authentication"
    UNEXPECTED = "unexpected"


class HealthState(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"
    DISABLED = "disabled"
    UNKNOWN = "unknown"


class AuditOutcome(StrEnum):
    ACCEPTED = "accepted"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"


class UsageOperation(StrEnum):
    SEARCH = "search"
    CONTENT_RETRIEVAL = "content_retrieval"
    VERIFICATION = "verification"


class LogEventContract(DomainModel):
    """The minimum fields every operational JSON log entry can rely on."""

    timestamp: UtcTimestamp
    level: Text
    service: Text
    service_version: Text
    environment: Text
    component: Text
    event: Text
    message: Text | None = None
    request_id: Text | None = None
    correlation_id: Text | None = None
    trace_id: Text | None = None
    span_id: Text | None = None
    workflow_id: Text | None = None
    task_id: Text | None = None
    attempt_number: Count | None = None
    provider_name: Text | None = None
    duration_ms: Count | None = None
    status: Text | None = None
    error_code: Text | None = None
    retryable: bool | None = None


class HealthComponent(DomainModel):
    name: Text
    state: HealthState
    required: bool = False
    detail: Text | None = None
    latency_ms: Count | None = None


class HealthReport(DomainModel):
    status: Literal["ok", "degraded", "not_ready"]
    components: tuple[HealthComponent, ...]
    checked_at: UtcTimestamp
