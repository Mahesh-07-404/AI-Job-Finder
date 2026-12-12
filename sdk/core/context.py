"""Credential-free context shared by application entry points."""

from uuid import UUID, uuid4

from pydantic import Field

from sdk.core.models.base import DomainModel
from sdk.core.models.research import ResearchBudget
from sdk.core.validation import UtcTimestamp


class ExecutionContext(DomainModel):
    """Immutable snapshot; adapters must also propagate task cancellation."""

    request_id: UUID = Field(default_factory=uuid4)
    run_id: UUID | None = None
    correlation_id: UUID = Field(default_factory=uuid4)
    user_id: UUID | None = None
    started_at: UtcTimestamp
    budget: ResearchBudget | None = None
    cancellation_requested: bool = False
