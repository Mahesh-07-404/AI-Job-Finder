"""Research state snapshots, budget and observed usage."""

from typing import Annotated, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import ResearchStage, ResearchState
from sdk.core.errors import ErrorDetail
from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobInput
from sdk.core.results import Result
from sdk.core.validation import (
    Amount,
    Count,
    Currency,
    PositiveCount,
    Text,
    UtcTimestamp,
)

TERMINAL_STATES = frozenset(
    {
        ResearchState.COMPLETED,
        ResearchState.PARTIAL,
        ResearchState.FAILED,
        ResearchState.CANCELLED,
    }
)


class ResearchBudget(DomainModel):
    max_requests: PositiveCount
    max_sources: PositiveCount
    max_tokens: PositiveCount
    max_duration_seconds: PositiveCount
    max_estimated_cost: Amount | None = None
    currency: Currency | None = None

    @model_validator(mode="after")
    def validate_currency(self) -> Self:
        if (self.max_estimated_cost is None) != (self.currency is None):
            raise ValueError("A cost ceiling requires an explicit currency.")
        return self


class ResearchUsage(DomainModel):
    requests_consumed: Count | None = None
    sources_retrieved: Count | None = None
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    elapsed_milliseconds: Count | None = None
    estimated_cost: Amount | None = None
    currency: Currency | None = None

    @model_validator(mode="after")
    def validate_currency(self) -> Self:
        if (self.estimated_cost is None) != (self.currency is None):
            raise ValueError("A usage cost requires an explicit currency.")
        return self


class ResearchRequest(DomainModel):
    job_input: JobInput
    budget: ResearchBudget
    idempotency_key: Text | None = None


class ResearchProgress(DomainModel):
    stage: ResearchStage
    percent_complete: Annotated[int, Field(ge=0, le=100, strict=True)] | None = None
    usage: ResearchUsage = Field(default_factory=ResearchUsage)


class ResearchRun(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    request: ResearchRequest
    state: ResearchState = ResearchState.QUEUED
    progress: ResearchProgress | None = None
    created_at: UtcTimestamp
    started_at: UtcTimestamp | None = None
    finished_at: UtcTimestamp | None = None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def validate_state(self) -> Self:
        if (self.state in TERMINAL_STATES) != (self.finished_at is not None):
            raise ValueError("Exactly terminal runs require a finish timestamp.")
        if (self.state == ResearchState.FAILED) != (self.error is not None):
            raise ValueError("Exactly failed runs require an error.")
        if self.state == ResearchState.QUEUED and self.started_at is not None:
            raise ValueError("Queued runs cannot have a start timestamp.")
        if self.state in {
            ResearchState.RUNNING,
            ResearchState.COMPLETED,
            ResearchState.PARTIAL,
        }:
            if self.started_at is None:
                raise ValueError("An executed run requires a start timestamp.")
        if self.started_at and self.started_at < self.created_at:
            raise ValueError("A run cannot start before creation.")
        if self.finished_at and self.finished_at < (self.started_at or self.created_at):
            raise ValueError("A run cannot finish before it starts.")
        return self


class ResearchOutput(DomainModel):
    run_id: UUID
    report_id: UUID | None = None
    usage: ResearchUsage = Field(default_factory=ResearchUsage)


type ResearchResult = Result[ResearchOutput]
