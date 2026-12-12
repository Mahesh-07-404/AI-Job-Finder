"""Manual application details and safe follow-up wording."""

from datetime import datetime, timedelta
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from sdk.core.enums import ApplicationStatus, DraftStatus, DraftType
from sdk.core.models.applications import ApplicationRecord
from sdk.core.models.base import DomainModel
from sdk.core.models.outreach import OutreachDraft
from sdk.core.validation import UtcTimestamp

type Note = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]


class ApplicationDetails(DomainModel):
    note: Note | None = None
    applied_at: UtcTimestamp | None = None
    interview_at: UtcTimestamp | None = None
    reminder_at: UtcTimestamp | None = None


class StatusUpdate(DomainModel):
    previous_status: ApplicationStatus
    status: ApplicationStatus
    occurred_at: UtcTimestamp | None = None

    @model_validator(mode="after")
    def changed(self) -> Self:
        if self.previous_status == self.status:
            raise ValueError("A manual update must change the status.")
        return self


class DraftEdit(DomainModel):
    expected_revision: int = Field(ge=1)
    subject: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
        ]
        | None
    ) = None
    body: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)
    ]


class DraftVersion(DomainModel):
    draft: OutreachDraft
    archived: bool = False


class FollowUp(DomainModel):
    available: bool
    reason: str
    earliest_at: UtcTimestamp | None = None


def followup(
    application: ApplicationRecord, details: ApplicationDetails, now: datetime
) -> FollowUp:
    if application.status not in {
        ApplicationStatus.APPLIED_MANUALLY,
        ApplicationStatus.RESPONSE_RECEIVED,
    }:
        return FollowUp(available=False, reason="status_does_not_support_follow_up")
    if details.applied_at is None or details.applied_at > now:
        return FollowUp(available=False, reason="manual_application_date_required")
    earliest = details.applied_at + timedelta(days=7)
    return FollowUp(
        available=now >= earliest,
        earliest_at=earliest,
        reason="available" if now >= earliest else "wait_period",
    )


def followup_draft(
    identifier: UUID,
    application: ApplicationRecord,
    title: str,
    details: ApplicationDetails,
    now: datetime,
) -> OutreachDraft:
    if not followup(application, details, now).available or details.applied_at is None:
        raise ValueError("The manual application history does not support follow-up.")
    role = " ".join(title.split())[:160]
    when = details.applied_at.date().isoformat()
    return OutreachDraft(
        id=identifier,
        draft_type=DraftType.FOLLOW_UP,
        status=DraftStatus.GENERATED,
        job_id=application.job_id,
        subject=f"Following up on my application for {role}",
        body=(
            f"Hello,\n\nI’m following up on my application for the {role} role, "
            f"submitted on {when}. I remain interested in the opportunity and "
            "would appreciate any update you can share.\n\nThank you for your time."
        ),
        created_at=now,
        updated_at=now,
    )
