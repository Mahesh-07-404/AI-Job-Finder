"""Source policy, immutable observations and claim-level provenance."""

from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.validation import ContentHash, SourceUrl, Text, UtcTimestamp


class SourcePolicy(DomainModel):
    permission: SourcePermission = SourcePermission.UNKNOWN
    basis: Text | None = None
    checked_at: UtcTimestamp | None = None
    retention_until: UtcTimestamp | None = None


class EvidenceSource(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    url: SourceUrl | None = None
    source_type: SourceType
    title: Text | None = None
    retrieved_at: UtcTimestamp
    published_at: UtcTimestamp | None = None
    content_hash: ContentHash | None = None
    policy: SourcePolicy = Field(default_factory=SourcePolicy)

    @model_validator(mode="after")
    def require_traceable_source(self) -> Self:
        if self.url is None and self.source_type != SourceType.USER_PROVIDED:
            raise ValueError("External evidence requires a source URL.")
        return self


class EvidenceReference(DomainModel):
    record_id: UUID
    source_id: UUID
    job_id: UUID | None = None


class EvidenceClaim(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    category: ClaimCategory
    statement: Text
    subject_id: UUID
    job_id: UUID | None = None


class EvidenceRecord(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    claim: EvidenceClaim
    source: EvidenceSource
    locator: Text | None = None
    excerpt: Text | None = None
    observed_at: UtcTimestamp
    status: EvidenceStatus = EvidenceStatus.UNKNOWN
    contradictions: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def validate_observation(self) -> Self:
        if self.observed_at < self.source.retrieved_at:
            raise ValueError("Observation must occur at or after retrieval.")
        if self.status == EvidenceStatus.SUPPORTED and (
            not (self.locator or self.excerpt)
            or self.source.policy.permission != SourcePermission.PERMITTED
            or self.contradictions
        ):
            raise ValueError(
                "Supported evidence needs a permitted source and a traceable citation."
            )
        if self.status == EvidenceStatus.CONFLICTING and not self.contradictions:
            raise ValueError("Conflicting evidence requires contradiction references.")
        if any(ref.record_id == self.id for ref in self.contradictions):
            raise ValueError("Evidence cannot contradict itself.")
        return self

    def reference(self) -> EvidenceReference:
        """Produce a reference consistent with this observation."""
        return EvidenceReference(
            record_id=self.id,
            source_id=self.source.id,
            job_id=self.claim.job_id,
        )


class EvidenceAssessment(DomainModel):
    status: EvidenceStatus = EvidenceStatus.UNKNOWN
    evidence: tuple[EvidenceReference, ...] = ()
    contradictions: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def validate_refs(self) -> Self:
        if self.status == EvidenceStatus.SUPPORTED and (
            not self.evidence or self.contradictions
        ):
            raise ValueError(
                "Supported assessment requires evidence without contradictions."
            )
        if self.status == EvidenceStatus.CONFLICTING and not self.contradictions:
            raise ValueError("Conflicting assessment requires contradicting evidence.")
        return self
