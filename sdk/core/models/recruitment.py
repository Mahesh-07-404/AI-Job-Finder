"""Published recruitment routes and vacancy-scoped relationships."""

from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import RecruitmentResponsibility, RecruitmentRouteType
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference
from sdk.core.results import Result
from sdk.core.validation import EmailAddress, SourceUrl

VACANCY_RESPONSIBILITIES = frozenset(
    {
        RecruitmentResponsibility.CONFIRMED_VACANCY_RECRUITER,
        RecruitmentResponsibility.CONFIRMED_VACANCY_HIRING_MANAGER,
    }
)
APPLICATION_ROUTE_TYPES = frozenset(
    {
        RecruitmentRouteType.OFFICIAL_APPLICATION,
        RecruitmentRouteType.OFFICIAL_RECRUITMENT_FORM,
    }
)


class RecruitmentRoute(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    company_id: UUID
    route_type: RecruitmentRouteType
    job_id: UUID | None = None
    department_id: UUID | None = None
    url: SourceUrl | None = None
    email: EmailAddress | None = None
    publication: Literal["published_for_recruitment"] | None = None
    evidence: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def validate_destination(self) -> Self:
        if (self.url is None) == (self.email is None):
            raise ValueError("A route must contain exactly one destination.")
        if not self.evidence:
            raise ValueError("A recruitment route requires source evidence.")
        if (self.email is None) != (self.publication is None):
            raise ValueError("Email requires explicit recruitment publication.")
        if self.route_type in APPLICATION_ROUTE_TYPES and self.url is None:
            raise ValueError("An official application or form requires a URL.")
        if (
            self.route_type == RecruitmentRouteType.RECRUITMENT_TEAM_EMAIL
            and self.email is None
        ):
            raise ValueError("This recruitment route requires an email address.")
        if self.route_type == RecruitmentRouteType.VACANCY_DESIGNATED_CONTACT and (
            self.job_id is None
            or not any(ref.job_id == self.job_id for ref in self.evidence)
        ):
            raise ValueError(
                "Vacancy-designated contacts require evidence for the same job."
            )
        return self


class HiringRelationship(DomainModel):
    route_id: UUID
    job_id: UUID | None = None
    responsibility: RecruitmentResponsibility = RecruitmentResponsibility.UNKNOWN
    evidence: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def validate_responsibility(self) -> Self:
        if (
            self.responsibility != RecruitmentResponsibility.UNKNOWN
            and not self.evidence
        ):
            raise ValueError("An asserted recruitment relationship requires evidence.")
        if self.responsibility in VACANCY_RESPONSIBILITIES and (
            self.job_id is None
            or not any(ref.job_id == self.job_id for ref in self.evidence)
        ):
            raise ValueError(
                "Confirmed vacancy responsibility requires job-scoped evidence."
            )
        return self


class RecruitmentFindings(DomainModel):
    recruitment_routes: tuple[RecruitmentRoute, ...] = ()
    relationships: tuple[HiringRelationship, ...] = ()


type RecruitmentResearchResult = Result[RecruitmentFindings]
