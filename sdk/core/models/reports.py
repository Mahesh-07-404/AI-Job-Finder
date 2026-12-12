"""Auditable report and explicit absence or failure outcomes."""

from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import ReportStatus
from sdk.core.errors import ErrorDetail
from sdk.core.models.base import DomainModel
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import EvidenceReference
from sdk.core.models.jobs import JobPosting
from sdk.core.models.recruitment import (
    APPLICATION_ROUTE_TYPES,
    HiringRelationship,
    RecruitmentRoute,
)
from sdk.core.models.research import ResearchUsage
from sdk.core.models.verification import VerificationResult
from sdk.core.validation import SourceUrl, Text, UtcTimestamp


class ReportSummary(DomainModel):
    overview: Text


class ReportLimitation(DomainModel):
    code: Text
    description: Text


class HiringIntelligenceReport(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    run_id: UUID
    status: ReportStatus
    job: JobPosting | None = None
    company: CompanyIdentity | None = None
    summary: ReportSummary | None = None
    recruitment_routes: tuple[RecruitmentRoute, ...] = ()
    hiring_relationships: tuple[HiringRelationship, ...] = ()
    evidence: tuple[EvidenceReference, ...] = ()
    verification: tuple[VerificationResult, ...] = ()
    official_application_fallback: SourceUrl | None = None
    limitations: tuple[ReportLimitation, ...] = ()
    usage: ResearchUsage = Field(default_factory=ResearchUsage)
    created_at: UtcTimestamp
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def validate_outcome(self) -> Self:
        failed = self.status == ReportStatus.FAILED
        if failed != (self.error is not None):
            raise ValueError("Exactly failed reports require an error.")
        if failed and (self.recruitment_routes or self.official_application_fallback):
            raise ValueError("Failed reports cannot present actionable routes.")
        if self.status == ReportStatus.PARTIAL and not self.limitations:
            raise ValueError("Partial reports require a limitation.")
        if self.status == ReportStatus.NOT_FOUND and any(
            route.route_type not in APPLICATION_ROUTE_TYPES
            for route in self.recruitment_routes
        ):
            raise ValueError(
                "Not-found reports may only display official fallback routes."
            )
        return self

    @model_validator(mode="after")
    def validate_route_references(self) -> Self:
        routes = {route.id: route for route in self.recruitment_routes}
        if len(routes) != len(self.recruitment_routes):
            raise ValueError("Report routes must have unique IDs.")
        if any(link.route_id not in routes for link in self.hiring_relationships):
            raise ValueError("Hiring relationships must reference a report route.")
        observations = {item.route_id: item for item in self.verification}
        if (
            len(observations) != len(self.verification)
            or not observations.keys() <= routes.keys()
        ):
            raise ValueError("Use one verification snapshot per report route.")
        job_id = self.job.id if self.job else None
        company_id = self.company.id if self.company else None
        if self.job and company_id and self.job.company_id not in {None, company_id}:
            raise ValueError("Report job and company must agree.")
        for route in routes.values():
            if route.job_id is not None and route.job_id != job_id:
                raise ValueError(
                    "Vacancy-specific routes must refer to the report job."
                )
            if company_id and route.company_id != company_id:
                raise ValueError("Report routes must belong to the report company.")
            assessment = observations.get(route.id)
            if route.email is not None and (
                assessment is None
                or not assessment.has_supported_ownership
                or not any(
                    ref in route.evidence for ref in assessment.provenance.evidence
                )
            ):
                raise ValueError(
                    "Report email routes require supported provenance and ownership."
                )
        if any(
            link.job_id is not None and link.job_id != job_id
            for link in self.hiring_relationships
        ):
            raise ValueError("Report relationships must refer to the report job.")
        if any(
            item.relevance.job_id is not None and item.relevance.job_id != job_id
            for item in self.verification
        ):
            raise ValueError("Verification relevance must refer to the report job.")
        return self
