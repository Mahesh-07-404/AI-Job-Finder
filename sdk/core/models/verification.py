"""Independent verification dimensions and immutable observations."""

from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import (
    DeliverabilityStatus,
    EvidenceStatus,
    RecruitmentResponsibility,
)
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceAssessment
from sdk.core.models.recruitment import VACANCY_RESPONSIBILITIES, RecruitmentRoute
from sdk.core.validation import Text, UtcTimestamp


class VerificationRequest(DomainModel):
    route: RecruitmentRoute


class EmailVerificationRequest(VerificationRequest):
    """Scope the technical check to an already published email route."""

    @model_validator(mode="after")
    def require_email(self) -> Self:
        if self.route.email is None:
            raise ValueError("Deliverability checks require a published email route.")
        return self


class OwnershipAssessment(EvidenceAssessment):
    """Evidence linking a published contact to its designated owner."""


class HiringRelevanceAssessment(EvidenceAssessment):
    responsibility: RecruitmentResponsibility = RecruitmentResponsibility.UNKNOWN
    job_id: UUID | None = None

    @model_validator(mode="after")
    def validate_relevance(self) -> Self:
        if self.responsibility in VACANCY_RESPONSIBILITIES and (
            self.status != EvidenceStatus.SUPPORTED
            or self.job_id is None
            or not any(ref.job_id == self.job_id for ref in self.evidence)
        ):
            raise ValueError(
                "Confirmed relevance requires supported vacancy-specific evidence."
            )
        return self


class FreshnessAssessment(EvidenceAssessment):
    """Freshness evidence and the date the information was observed as current."""

    last_seen_current_at: UtcTimestamp | None = None


class DeliverabilityAssessment(DomainModel):
    status: DeliverabilityStatus = DeliverabilityStatus.NOT_CHECKED
    provider_id: Text | None = None
    checked_at: UtcTimestamp | None = None

    @model_validator(mode="after")
    def require_check_metadata(self) -> Self:
        if self.status in {
            DeliverabilityStatus.VALID,
            DeliverabilityStatus.INVALID,
            DeliverabilityStatus.ACCEPT_ALL,
            DeliverabilityStatus.PROVIDER_UNAVAILABLE,
        } and not (self.provider_id and self.checked_at):
            raise ValueError(
                "A technical result requires its provider and check timestamp."
            )
        return self


class VerificationResult(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    route_id: UUID
    observed_at: UtcTimestamp
    provenance: EvidenceAssessment = Field(default_factory=EvidenceAssessment)
    ownership: OwnershipAssessment = Field(default_factory=OwnershipAssessment)
    relevance: HiringRelevanceAssessment = Field(
        default_factory=HiringRelevanceAssessment
    )
    freshness: FreshnessAssessment = Field(default_factory=FreshnessAssessment)
    mail_routing: Literal[
        "mx",
        "implicit_mx",
        "null_mx",
        "no_domain",
        "no_route",
        "temporary_failure",
        "inconclusive",
        "not_checked",
    ] = "not_checked"
    mail_syntax_valid: bool | None = None
    deliverability: DeliverabilityAssessment = Field(
        default_factory=DeliverabilityAssessment
    )

    @property
    def has_supported_ownership(self) -> bool:
        """Require supported source provenance and ownership together."""
        return (
            self.provenance.status == self.ownership.status == EvidenceStatus.SUPPORTED
        )
