"""Durable, versioned execution records, separate from business research runs."""

from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.career import CareerArtifact
from sdk.contacts.ownership import ContactPublication
from sdk.core import ResearchBudget, ResearchUsage
from sdk.core.enums import ResearchState
from sdk.core.errors import ErrorDetail, WorkflowError
from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobPosting
from sdk.core.validation import Count, PositiveCount, UtcTimestamp
from sdk.jobs.report import AnalysisInput, JobIntelligenceReport
from sdk.research.agent_plan import ResearchPlan
from sdk.research.agent_review import Finding, FindingReview
from sdk.research.diagnostic import DiagnosticResult
from sdk.research.knowledge import IndexBatch
from sdk.research.models import ResearchInput, ResearchReport

type Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
type Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]


class State(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    RETRY_PENDING = "retry_pending"
    CANCELLATION_REQUESTED = "cancellation_requested"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"


TERMINAL = frozenset(
    {
        State.COMPLETED,
        State.PARTIAL,
        State.FAILED,
        State.CANCELLED,
        State.TIMED_OUT,
    }
)
_TRANSITIONS = {
    State.QUEUED: {State.RUNNING, State.CANCELLED, State.TIMED_OUT, State.FAILED},
    State.RUNNING: {
        State.COMPLETED,
        State.PARTIAL,
        State.FAILED,
        State.TIMED_OUT,
        State.CANCELLATION_REQUESTED,
        State.CANCELLED,
        State.RETRY_PENDING,
    },
    State.RETRY_PENDING: {
        State.RUNNING,
        State.CANCELLED,
        State.TIMED_OUT,
        State.FAILED,
    },
    State.CANCELLATION_REQUESTED: {State.CANCELLED},
}


class TaskState(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class RetryPolicy(DomainModel):
    attempts: Annotated[int, Field(ge=1, le=8)] = 3
    initial_delay_seconds: Annotated[int, Field(ge=0, le=60)] = 2
    max_delay_seconds: Annotated[int, Field(ge=1, le=300)] = 30

    @model_validator(mode="after")
    def check_delay(self) -> Self:
        if self.initial_delay_seconds > self.max_delay_seconds:
            raise ValueError("Retry delay exceeds its cap.")
        return self


class TaskDefinition(DomainModel):
    name: Name
    version: Literal[1] = 1
    timeout_seconds: Annotated[int, Field(ge=1, le=180)] = 10
    queue: Literal["workflow"] = "workflow"
    idempotent: bool = False
    retry: RetryPolicy = Field(default_factory=RetryPolicy)
    reservation: ResearchUsage = Field(default_factory=ResearchUsage)


class WorkflowStep(DomainModel):
    id: Name
    task: Name
    dependencies: tuple[Name, ...] = ()
    optional: bool = False
    when: Literal["always", "positive"] = "always"


class WorkflowDefinition(DomainModel):
    name: Name
    version: Literal[1] = 1
    steps: Annotated[tuple[WorkflowStep, ...], Field(min_length=1, max_length=16)]

    @model_validator(mode="after")
    def validate_graph(self) -> Self:
        pending = {step.id: set(step.dependencies) for step in self.steps}
        if len(pending) != len(self.steps):
            raise ValueError("Duplicate step.")
        resolved: set[str] = set()
        while pending:
            ready = {name for name, deps in pending.items() if deps <= resolved}
            if not ready:
                raise ValueError("Workflow has a cycle or missing dependency.")
            resolved |= ready
            pending = {
                name: deps for name, deps in pending.items() if name not in ready
            }
        return self


class DiagnosticInput(DomainModel):
    sample: Annotated[int, Field(ge=0, le=1000, strict=True)] = 7


class TaskResult(DomainModel):
    value: int = 0
    career_artifact: CareerArtifact | None = None
    career_profile_digest: str | None = None
    agent_plan: ResearchPlan | None = None
    agent_findings: tuple[Finding, ...] = ()
    agent_reviews: tuple[FindingReview, ...] = ()
    source_listings: tuple[JobPosting, ...] = ()
    diagnostic_checkpoint: DiagnosticResult | None = None
    analysis: JobIntelligenceReport | None = None
    research: ResearchReport | None = None
    index_batch: IndexBatch | None = None
    publications: tuple[ContactPublication, ...] = ()


class TaskRun(DomainModel):
    step_id: Name
    state: TaskState = TaskState.PENDING
    attempts: Count = 0
    dispatches: Count = 0
    ticket: UUID | None = None
    available_at: UtcTimestamp | None = None
    lease_id: UUID | None = None
    lease_until: UtcTimestamp | None = None
    result: TaskResult | None = None
    error: ErrorDetail | None = None


class TaskRequest(DomainModel):
    traceparent: (
        Annotated[str, Field(pattern=r"^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$")]
        | None
    ) = None
    run_id: UUID
    step_id: Name
    ticket: UUID


class WorkflowEvent(DomainModel):
    event_version: Literal[1] = 1
    id: UUID = Field(default_factory=uuid4)
    event_type: str
    occurred_at: UtcTimestamp
    correlation_id: UUID
    step_id: Name | None = None
    attempt: Count | None = None
    duration_ms: Count | None = None
    reason: str | None = None


class WorkflowRun(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    owner_id: UUID
    correlation_id: UUID = Field(default_factory=uuid4)
    definition: WorkflowDefinition
    input: DiagnosticInput | AnalysisInput | ResearchInput
    key: Key
    state: State = State.QUEUED
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    priority: int = 0
    scheduled_at: UtcTimestamp | None = None
    deadline: UtcTimestamp
    budget: ResearchBudget
    usage: ResearchUsage = Field(default_factory=ResearchUsage)
    max_attempts: PositiveCount
    attempts: Count = 0
    tasks: tuple[TaskRun, ...]
    parent_id: UUID | None = None
    error: ErrorDetail | None = None

    @property
    def research_state(self) -> ResearchState:
        return {
            State.RETRY_PENDING: ResearchState.RUNNING,
            State.CANCELLATION_REQUESTED: ResearchState.RUNNING,
            State.TIMED_OUT: ResearchState.FAILED,
        }.get(self.state) or ResearchState(self.state.value)


def evolve[T: DomainModel](value: T, **fields: object) -> T:
    return type(value).model_validate(value.model_dump() | fields)


def transition(run: WorkflowRun, state: State, now: UtcTimestamp) -> WorkflowRun:
    if state != run.state and state not in _TRANSITIONS.get(run.state, set()):
        raise WorkflowError()
    return evolve(run, state=state, updated_at=now)


class WorkflowProgress(DomainModel):
    run_id: UUID
    completed: Count
    failed: Count
    skipped: Count
    pending: Count
    total: PositiveCount
    percent: Annotated[int, Field(ge=0, le=100)]
    active_steps: tuple[Name, ...]
    updated_at: UtcTimestamp
    message: str
