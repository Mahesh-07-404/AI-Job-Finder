"""Provider-independent observability contracts for the Hiring Intelligence SDK.

Only pure modules are imported here. Framework-specific instrumentation lives
under ``sdk.observability.instrumentation`` and is imported by composition roots.
"""

from sdk.observability.audit import (
    AuditAction,
    AuditEvent,
    AuditSink,
    audit_event,
    audit_fields,
    emit_audit,
)
from sdk.observability.configuration import (
    ObservabilityConfig,
    configure_runtime,
    reset_runtime_config,
    runtime_config,
)
from sdk.observability.context import (
    ObservationContext,
    bind_context,
    context_scope,
    current_context,
    decode_task_context,
    encode_task_context,
    new_identifier,
    request_context,
    reset_context,
    task_context,
    validate_identifier,
)
from sdk.observability.errors import (
    ErrorObservation,
    classify_exception,
    record_error,
    safe_error_message,
)
from sdk.observability.health import evaluate, probe, telemetry_component
from sdk.observability.models import (
    AuditOutcome,
    Component,
    ErrorCategory,
    HealthComponent,
    HealthReport,
    HealthState,
    LogEventContract,
    ObservationStatus,
    UsageOperation,
)
from sdk.observability.redaction import (
    REDACTED,
    redact,
    redact_exception,
    redact_headers,
    redact_mapping,
    scrub_text,
)
from sdk.observability.timers import Stopwatch, timed
from sdk.observability.usage import (
    AIUsageObservation,
    ResearchUsageObservation,
    VerificationObservation,
    budget_exhausted,
    observe_budget,
    record_ai_usage,
    record_research_usage,
    record_verification_usage,
)

__all__ = [
    "AIUsageObservation",
    "AuditAction",
    "AuditEvent",
    "AuditOutcome",
    "AuditSink",
    "Component",
    "ErrorCategory",
    "ErrorObservation",
    "HealthComponent",
    "HealthReport",
    "HealthState",
    "LogEventContract",
    "ObservationContext",
    "ObservationStatus",
    "ObservabilityConfig",
    "REDACTED",
    "ResearchUsageObservation",
    "Stopwatch",
    "UsageOperation",
    "VerificationObservation",
    "audit_event",
    "audit_fields",
    "bind_context",
    "budget_exhausted",
    "classify_exception",
    "configure_runtime",
    "context_scope",
    "current_context",
    "decode_task_context",
    "emit_audit",
    "encode_task_context",
    "evaluate",
    "new_identifier",
    "observe_budget",
    "probe",
    "record_ai_usage",
    "record_error",
    "record_research_usage",
    "record_verification_usage",
    "redact",
    "redact_exception",
    "redact_headers",
    "redact_mapping",
    "request_context",
    "reset_context",
    "reset_runtime_config",
    "runtime_config",
    "safe_error_message",
    "scrub_text",
    "task_context",
    "telemetry_component",
    "timed",
    "validate_identifier",
]
