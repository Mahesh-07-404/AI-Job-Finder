"""User-controlled application tracking and observed status changes."""

from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import ApplicationStatus
from sdk.core.models.base import DomainModel
from sdk.core.validation import UtcTimestamp


class ApplicationRecord(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    user_id: UUID
    job_id: UUID
    status: ApplicationStatus = ApplicationStatus.SAVED
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("Application updates cannot precede creation.")
        return self


class ApplicationStatusChange(DomainModel):
    application_id: UUID
    actor_user_id: UUID
    previous_status: ApplicationStatus
    status: ApplicationStatus
    changed_at: UtcTimestamp

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if self.previous_status == self.status:
            raise ValueError("Application status did not change.")
        return self
