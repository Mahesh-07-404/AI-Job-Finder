"""Append-oriented audit contracts shared with durable workflow persistence."""

from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Protocol
from uuid import UUID, uuid4

from pydantic import Field, StringConstraints

from sdk.core.models.base import DomainModel
from sdk.core.validation import Text, UtcTimestamp
from sdk.observability.models import AuditOutcome
from sdk.observability.redaction import redact_mapping

type Ref = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$",
    ),
]
type Action = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=4,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_.]{3,63}$",
    ),
]


class AuditAction(StrEnum):
    WORKFLOW_SUBMITTED = "workflow.submitted"
    WORKFLOW_CANCEL_REQUESTED = "workflow.cancel_requested"
    WORKFLOW_CANCELLED = "workflow.cancelled"
    WORKFLOW_RETRIED = "workflow.retried"
    WORKFLOW_REJECTED = "workflow.rejected"
    POLICY_REJECTION = "policy.rejection"
    CONFIGURATION_CHANGED = "configuration.changed"
    ADMINISTRATIVE_ACTION = "admin.action"
    REPORT_GENERATED = "report.generated"
    DRAFT_GENERATED = "draft.generated"
    DATA_DELETED = "data.deleted"


class AuditEvent(DomainModel):
    """A safe, durable record of a significant action.

    Metadata must contain references and bounded status values only. It is
    redacted before persistence as a final guard against accidental secrets.
    """

    event_version: int = 1
    id: UUID = Field(default_factory=uuid4)
    occurred_at: UtcTimestamp
    action: Action
    outcome: AuditOutcome
    actor_ref: Ref | None = None
    target_ref: Ref | None = None
    correlation_id: Text | None = None
    metadata: dict[str, object] = Field(default_factory=dict)


class AuditSink(Protocol):
    """Durable sink implemented by the application persistence layer."""

    async def append(self, event: AuditEvent) -> None: ...


def audit_event(
    *,
    action: AuditAction | str,
    outcome: AuditOutcome,
    actor_ref: str | None = None,
    target_ref: str | None = None,
    correlation_id: str | None = None,
    occurred_at: UtcTimestamp,
    metadata: Mapping[str, object] | None = None,
) -> AuditEvent:
    return AuditEvent(
        occurred_at=occurred_at,
        action=action,
        outcome=outcome,
        actor_ref=actor_ref,
        target_ref=target_ref,
        correlation_id=correlation_id,
        metadata=redact_mapping(metadata or {}),
    )


def audit_fields(event: AuditEvent) -> dict[str, object]:
    return {
        "audit_id": str(event.id),
        "action": event.action,
        "outcome": event.outcome.value,
        "actor_ref": event.actor_ref,
        "target_ref": event.target_ref,
        "correlation_id": event.correlation_id,
        "occurred_at": event.occurred_at.isoformat().replace("+00:00", "Z"),
        "metadata": event.metadata,
    }


def emit_audit(event: AuditEvent) -> None:
    """Emit the structured audit log after durable persistence succeeds."""
    from sdk.observability.logger import get_logger

    get_logger("security").info("audit.event", **audit_fields(event))


__all__ = [
    "AuditAction",
    "AuditEvent",
    "AuditOutcome",
    "audit_event",
    "audit_fields",
    "emit_audit",
]
