"""Draft creation, revision and export contracts."""

from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import DraftStatus, DraftType
from sdk.core.models.base import DomainModel
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.core.validation import EmailAddress, PositiveCount, Text, UtcTimestamp


class DraftRequest(DomainModel):
    draft_type: DraftType
    job_id: UUID | None = None
    report_id: UUID | None = None
    recruitment_route_id: UUID | None = None
    candidate_profile_id: UUID | None = None
    candidate_facts: tuple[Text, ...] = ()


class OutreachDraft(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    draft_type: DraftType
    status: DraftStatus = DraftStatus.GENERATED
    job_id: UUID | None = None
    report_id: UUID | None = None
    recruitment_route: RecruitmentRoute | None = None
    recipient: EmailAddress | None = None
    subject: Text | None = None
    body: Text
    supporting_candidate_facts: tuple[Text, ...] = ()
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    revision: PositiveCount = 1

    @model_validator(mode="after")
    def validate_draft(self) -> Self:
        route = self.recruitment_route
        if self.recipient and (route is None or route.email != self.recipient):
            raise ValueError(
                "A draft recipient must be the published address of its route."
            )
        if (
            route is not None
            and route.job_id is not None
            and route.job_id != self.job_id
        ):
            raise ValueError("Draft job must match the recruitment route.")
        if self.updated_at < self.created_at:
            raise ValueError("Draft updates cannot precede creation.")
        return self


class DraftRevision(DomainModel):
    draft_id: UUID
    revision: PositiveCount
    subject: Text | None = None
    body: Text
    revised_at: UtcTimestamp


class DraftExport(DomainModel):
    draft_id: UUID
    revision: PositiveCount
    format: Literal["text", "markdown"]
    content: Text
    exported_at: UtcTimestamp
