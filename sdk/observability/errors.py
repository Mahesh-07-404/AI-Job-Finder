"""Safe operational error classification independent of vendor exception text."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sdk.core.errors import ErrorCode, HiringIntelligenceError
from sdk.observability.models import ErrorCategory

_RETRYABLE = frozenset(
    {
        ErrorCategory.DATABASE_UNAVAILABLE,
        ErrorCategory.WORKER_UNAVAILABLE,
        ErrorCategory.TASK_TIMEOUT,
        ErrorCategory.PROVIDER_UNAVAILABLE,
        ErrorCategory.PROVIDER_RATE_LIMIT,
    }
)

_MESSAGES = {
    ErrorCategory.CONFIGURATION: "Configuration is invalid.",
    ErrorCategory.DATABASE_UNAVAILABLE: "The database is unavailable.",
    ErrorCategory.DATABASE_INTEGRITY: "The database rejected the operation.",
    ErrorCategory.WORKER_UNAVAILABLE: "The background worker is unavailable.",
    ErrorCategory.WORKFLOW_FAILURE: "The workflow could not be completed.",
    ErrorCategory.TASK_TIMEOUT: "The task exceeded its execution budget.",
    ErrorCategory.BUDGET_EXHAUSTION: "The execution budget is exhausted.",
    ErrorCategory.POLICY_VIOLATION: "The action was rejected by policy.",
    ErrorCategory.UNSUPPORTED_SOURCE: "The source is not supported.",
    ErrorCategory.PROVIDER_UNAVAILABLE: "An external provider is unavailable.",
    ErrorCategory.PROVIDER_RATE_LIMIT: "An external provider rate limit was reached.",
    ErrorCategory.AUTHENTICATION: "Authentication was rejected.",
    ErrorCategory.UNEXPECTED: "An unexpected application error occurred.",
}

_CODE_MAP = {
    ErrorCode.CONFIGURATION: ErrorCategory.CONFIGURATION,
    ErrorCode.PROVIDER_UNAVAILABLE: ErrorCategory.PROVIDER_UNAVAILABLE,
    ErrorCode.PROVIDER_TIMEOUT: ErrorCategory.PROVIDER_UNAVAILABLE,
    ErrorCode.PROVIDER_RATE_LIMIT: ErrorCategory.PROVIDER_RATE_LIMIT,
    ErrorCode.PROVIDER_AUTHENTICATION: ErrorCategory.AUTHENTICATION,
    ErrorCode.BUDGET_EXCEEDED: ErrorCategory.BUDGET_EXHAUSTION,
    ErrorCode.POLICY_VIOLATION: ErrorCategory.POLICY_VIOLATION,
    ErrorCode.UNSUPPORTED_SOURCE: ErrorCategory.UNSUPPORTED_SOURCE,
    ErrorCode.WORKFLOW: ErrorCategory.WORKFLOW_FAILURE,
    ErrorCode.REPOSITORY: ErrorCategory.DATABASE_UNAVAILABLE,
}


@dataclass(frozen=True, slots=True)
class ErrorObservation:
    code: str
    category: ErrorCategory
    message: str
    retryable: bool
    component: str
    correlation_id: str | None = None
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    error_type: str = "Exception"

    def as_fields(self) -> dict[str, object]:
        return {
            "error_code": self.code,
            "error_category": self.category.value,
            "message": self.message,
            "error_type": self.error_type,
            "retryable": self.retryable,
            "component": self.component,
            "correlation_id": self.correlation_id,
            "timestamp": self.occurred_at.isoformat().replace("+00:00", "Z"),
        }


def classify_exception(
    error: BaseException,
    *,
    component: str = "application",
    category: ErrorCategory | None = None,
) -> ErrorObservation:
    """Map an exception to a fixed, safe category without retaining its message."""
    code = type(error).__name__
    selected = category
    retryable = False
    if category is None and isinstance(error, HiringIntelligenceError):
        selected = _CODE_MAP.get(error.detail.code, ErrorCategory.UNEXPECTED)
        retryable = error.detail.retryable
        code = error.detail.code.value
    elif category is None:
        name = type(error).__name__.lower()
        if isinstance(error, TimeoutError) or "timelimit" in name:
            selected = ErrorCategory.TASK_TIMEOUT
        elif "integrity" in name:
            selected = ErrorCategory.DATABASE_INTEGRITY
        elif "operational" in name or "interfaceerror" in name or "dbapi" in name:
            selected = ErrorCategory.DATABASE_UNAVAILABLE
        elif "connection" in name:
            selected = {
                "database": ErrorCategory.DATABASE_UNAVAILABLE,
                "worker": ErrorCategory.WORKER_UNAVAILABLE,
            }.get(component, ErrorCategory.UNEXPECTED)
        else:
            selected = ErrorCategory.UNEXPECTED
    selected = selected or ErrorCategory.UNEXPECTED
    if category is not None:
        retryable = selected in _RETRYABLE
    return ErrorObservation(
        code=code,
        category=selected,
        message=_MESSAGES[selected],
        retryable=retryable,
        component=component,
        error_type=type(error).__name__,
    )


def safe_error_message(category: ErrorCategory) -> str:
    return _MESSAGES[category]


def category_for_code(code: ErrorCode) -> ErrorCategory:
    """Map a public SDK error code to a bounded observability category."""
    return _CODE_MAP.get(code, ErrorCategory.UNEXPECTED)


def record_error(
    error: BaseException,
    *,
    component: str,
    category: ErrorCategory | None = None,
    correlation_id: str | None = None,
) -> ErrorObservation:
    """Log and meter a failure without exposing raw infrastructure details."""
    from sdk.observability.logger import get_logger
    from sdk.observability.metrics import get_metrics
    from sdk.observability.tracing import record_error_on_span

    observation = classify_exception(error, component=component, category=category)
    if correlation_id is not None:
        observation = ErrorObservation(
            code=observation.code,
            category=observation.category,
            message=observation.message,
            retryable=observation.retryable,
            component=observation.component,
            correlation_id=correlation_id,
            occurred_at=observation.occurred_at,
            error_type=observation.error_type,
        )
    get_logger(component).error(
        "error.observed",
        **observation.as_fields(),
    )
    get_metrics().application_error(
        component=component,
        category=observation.category.value,
        retryable=observation.retryable,
    )
    record_error_on_span(observation)
    return observation


def exception_type(error: BaseException) -> str:
    """Return only the exception class name for diagnostic correlation."""
    return type(error).__name__


def error_attributes(observation: ErrorObservation) -> dict[str, Any]:
    return {
        "error.code": observation.code,
        "error.category": observation.category.value,
        "retryable": observation.retryable,
        "component": observation.component,
    }
