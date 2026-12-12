"""Versioned event envelope and typed payloads for offline serialization."""

from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.errors import ErrorDetail
from sdk.core.models.applications import ApplicationStatusChange
from sdk.core.models.base import DomainModel
from sdk.core.validation import PositiveCount, UtcTimestamp
from sdk.core.version import EVENT_VERSION


class JobEventData(DomainModel):
    job_id: UUID


class CompanyEventData(DomainModel):
    company_id: UUID


class ResearchEventData(DomainModel):
    run_id: UUID
    report_id: UUID | None = None
    error: ErrorDetail | None = None


class EvidenceEventData(DomainModel):
    record_id: UUID
    claim_id: UUID


class VerificationEventData(DomainModel):
    observation_id: UUID
    route_id: UUID


class ReportEventData(DomainModel):
    report_id: UUID
    run_id: UUID


class DraftEventData(DomainModel):
    draft_id: UUID
    revision: PositiveCount


class EventEnvelope[T: DomainModel](DomainModel):
    event_id: UUID = Field(default_factory=uuid4)
    event_version: Literal[1] = EVENT_VERSION
    occurred_at: UtcTimestamp
    correlation_id: UUID
    aggregate_id: UUID | None = None
    payload: T


class JobEvent(EventEnvelope[JobEventData]):
    event_type: Literal["job.resolved", "job.normalized"]


class CompanyEvent(EventEnvelope[CompanyEventData]):
    event_type: Literal["company.resolved"] = "company.resolved"


class ResearchEvent(EventEnvelope[ResearchEventData]):
    event_type: Literal[
        "research.started",
        "research.completed",
        "research.partial",
        "research.failed",
        "research.cancelled",
    ]

    @model_validator(mode="after")
    def validate_failure_event(self) -> Self:
        if (self.event_type == "research.failed") != (self.payload.error is not None):
            raise ValueError("Exactly failed research events require an error.")
        return self


class EvidenceEvent(EventEnvelope[EvidenceEventData]):
    event_type: Literal["evidence.recorded"] = "evidence.recorded"


class VerificationEvent(EventEnvelope[VerificationEventData]):
    event_type: Literal["verification.completed"] = "verification.completed"


class ReportEvent(EventEnvelope[ReportEventData]):
    event_type: Literal["report.generated"] = "report.generated"


class DraftEvent(EventEnvelope[DraftEventData]):
    event_type: Literal["draft.generated", "draft.updated"]


class ApplicationEvent(EventEnvelope[ApplicationStatusChange]):
    event_type: Literal["application.status_changed"] = "application.status_changed"


type DomainEvent = Annotated[
    JobEvent
    | CompanyEvent
    | ResearchEvent
    | EvidenceEvent
    | VerificationEvent
    | ReportEvent
    | DraftEvent
    | ApplicationEvent,
    Field(discriminator="event_type"),
]
