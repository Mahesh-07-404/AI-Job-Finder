"""Inputs, references and observations for job postings."""

from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import EmploymentType, JobSource, JobStatus, WorkplaceType
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference
from sdk.core.results import Result
from sdk.core.validation import Amount, Count, Currency, SourceUrl, Text, UtcTimestamp


class JobInput(DomainModel):
    url: SourceUrl | None = None
    description: Text | None = None
    company_name: Text | None = None
    job_title: Text | None = None
    context: Text | None = None

    @model_validator(mode="after")
    def validate_input(self) -> Self:
        if (self.company_name is None) != (self.job_title is None):
            raise ValueError("Company name and job title must be supplied together.")
        if self.url is None and self.description is None and self.company_name is None:
            raise ValueError(
                "A job URL, description, or company and title is required."
            )
        return self


class JobLocation(DomainModel):
    city: Text | None = None
    region: Text | None = None
    country: Text | None = None
    description: Text | None = None


class JobRequirements(DomainModel):
    skills: tuple[Text, ...] = ()
    preferred_skills: tuple[Text, ...] = ()
    fresher_eligible: bool | None = None
    minimum_experience_months: Count | None = None
    maximum_experience_months: Count | None = None

    @model_validator(mode="after")
    def validate_experience(self) -> Self:
        minimum, maximum = (
            self.minimum_experience_months,
            self.maximum_experience_months,
        )
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError("Minimum experience cannot exceed the maximum.")
        return self


class SalaryRange(DomainModel):
    currency: Currency
    period: Text | None = None
    minimum: Amount | None = None
    maximum: Amount | None = None

    @model_validator(mode="after")
    def validate_amounts(self) -> Self:
        if self.minimum is None and self.maximum is None:
            raise ValueError("Salary requires at least one amount.")
        if (
            self.minimum is not None
            and self.maximum is not None
            and self.minimum > self.maximum
        ):
            raise ValueError("Minimum salary cannot exceed the maximum.")
        return self


class JobReference(DomainModel):
    job_id: UUID | None = None
    external_id: Text | None = None
    source: JobSource = JobSource.UNKNOWN
    canonical_url: SourceUrl | None = None

    @model_validator(mode="after")
    def require_identifier(self) -> Self:
        if not (self.job_id or self.external_id or self.canonical_url):
            raise ValueError("A job reference needs an identifier or canonical URL.")
        if self.external_id is not None and self.source == JobSource.UNKNOWN:
            raise ValueError("External identifiers require a source.")
        return self


class JobPosting(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    external_id: Text | None = None
    title: Text
    raw_title: Text | None = None
    company_name: Text | None = None
    source_platform: Text | None = None
    company_id: UUID | None = None
    source: JobSource = JobSource.UNKNOWN
    original_url: SourceUrl | None = None
    canonical_url: SourceUrl | None = None
    official_application_url: SourceUrl | None = None
    department: Text | None = None
    description: Text | None = None
    responsibilities: Text | None = None
    qualifications: Text | None = None
    education: Text | None = None
    requirements: JobRequirements = Field(default_factory=JobRequirements)
    employment_type: EmploymentType = EmploymentType.UNKNOWN
    workplace_type: WorkplaceType = WorkplaceType.UNKNOWN
    location: JobLocation | None = None
    locations: tuple[JobLocation, ...] = ()
    remote_eligibility: tuple[JobLocation, ...] = ()
    raw_salary: Text | None = None
    salary: SalaryRange | None = None
    published_at: UtcTimestamp | None = None
    expires_at: UtcTimestamp | None = None
    last_observed_at: UtcTimestamp | None = None
    first_observed_at: UtcTimestamp
    last_verified_at: UtcTimestamp | None = None
    status: JobStatus = JobStatus.UNKNOWN
    evidence: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def check_source_and_timestamps(self) -> Self:
        if self.external_id is not None and self.source == JobSource.UNKNOWN:
            raise ValueError("External identifiers require a source.")
        if self.last_verified_at and self.last_verified_at < self.first_observed_at:
            raise ValueError("Verification cannot precede first observation.")
        return self


type JobExtractionResult = Result[JobPosting]
