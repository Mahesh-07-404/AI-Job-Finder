"""Typed job analysis submission and completed observation."""

from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, field_validator, model_validator

from sdk.company.resolver import CompanyResolution
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.jobs import JobInput, JobPosting
from sdk.jobs.resolver import ResolvedInput, resolve, validate_url


class AnalysisInput(JobInput):
    @field_validator("url", mode="before")
    @classmethod
    def check_original_url(cls, value: object) -> object:
        if isinstance(value, str):
            validate_url(value)
        return value

    @model_validator(mode="after")
    def validate_analysis(self) -> Self:
        for value, limit in (
            (self.description, 60000),
            (self.company_name, 300),
            (self.job_title, 300),
            (self.context, 2000),
        ):
            if value and len(value) > limit:
                raise ValueError("Job analysis input exceeds its size limit.")
        resolve(self)
        return self


class JobIntelligenceReport(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    status: Literal["complete", "partial", "unavailable"]
    job: JobPosting | None = None
    company: CompanyResolution
    source: ResolvedInput
    evidence: tuple[EvidenceRecord, ...] = ()
    possible_duplicate_ids: tuple[UUID, ...] = ()
    limitations: tuple[str, ...] = ()
