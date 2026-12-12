"""Provider-independent ports for jobs, research, verification and storage.

Async calls propagate task cancellation. Translate operational exceptions to SDK
errors. Return expected outcomes via Result where the signature declares it.
"""

from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import Field

from sdk.core.context import ExecutionContext
from sdk.core.interfaces.metadata import ProviderMetadata
from sdk.core.models.base import DomainModel
from sdk.core.models.companies import CompanyResolutionResult
from sdk.core.models.evidence import EvidenceSource, SourcePolicy
from sdk.core.models.jobs import JobExtractionResult, JobInput, JobReference
from sdk.core.models.recruitment import RecruitmentResearchResult
from sdk.core.models.verification import (
    DeliverabilityAssessment,
    EmailVerificationRequest,
)
from sdk.core.results import Result
from sdk.core.validation import Count, PositiveCount, SourceUrl, Text, UtcTimestamp


class Provider(Protocol):
    """Expose a stable identifier and capability metadata."""

    @property
    def metadata(self) -> ProviderMetadata: ...


class SearchRequest(DomainModel):
    query: Annotated[Text, Field(max_length=400)]
    max_results: PositiveCount
    country: Annotated[str, Field(pattern=r"^[A-Za-z]{2}$")] | None = None
    language: Annotated[str, Field(pattern=r"^[a-z]{2}$")] | None = None
    freshness: Literal["day", "week", "month", "year"] | None = None
    approved_domains: Annotated[tuple[Text, ...], Field(max_length=10)] = ()


class SearchHit(DomainModel):
    url: SourceUrl
    title: Text | None = None
    excerpt: Text | None = None
    provider: Text | None = None
    rank: PositiveCount | None = None
    observed_at: UtcTimestamp | None = None
    published_at: UtcTimestamp | None = None


class ContentRequest(DomainModel):
    url: SourceUrl
    policy: SourcePolicy


class SourceDocument(DomainModel):
    source: EvidenceSource
    text: Text


class CompanyResolutionRequest(DomainModel):
    job: JobReference
    company_name: Text | None = None


class RecruitmentRouteRequest(DomainModel):
    company_id: UUID
    job_id: UUID | None = None


class DocumentUpload(DomainModel):
    document_id: UUID
    media_type: Text
    content: bytes = Field(repr=False)


class StoredDocument(DomainModel):
    document_id: UUID
    media_type: Text
    size_bytes: Count


class JobSourceProvider(Provider, Protocol):
    """Resolve and extract job data from supported inputs."""

    async def extract(
        self, job: JobInput, context: ExecutionContext
    ) -> JobExtractionResult: ...


class SearchProvider(Provider, Protocol):
    """Search within provider access terms and the supplied budget."""

    async def search(
        self,
        request: SearchRequest,
        context: ExecutionContext,
    ) -> Result[tuple[SearchHit, ...]]: ...


class ContentExtractionProvider(Provider, Protocol):
    """Retrieve content after access and network policy gates."""

    async def extract_content(
        self,
        request: ContentRequest,
        context: ExecutionContext,
    ) -> Result[SourceDocument]: ...


class CompanyResolutionProvider(Provider, Protocol):
    """Find possible or evidence-confirmed organization identities."""

    async def resolve_company(
        self,
        request: CompanyResolutionRequest,
        context: ExecutionContext,
    ) -> CompanyResolutionResult: ...


class RecruitmentRouteProvider(Provider, Protocol):
    """Return explicitly published recruitment routes with provenance."""

    async def find_recruitment_routes(
        self,
        request: RecruitmentRouteRequest,
        context: ExecutionContext,
    ) -> RecruitmentResearchResult: ...


class EmailVerificationProvider(Provider, Protocol):
    """Check technical deliverability of a published route only."""

    async def check_deliverability(
        self,
        request: EmailVerificationRequest,
        context: ExecutionContext,
    ) -> DeliverabilityAssessment: ...


class DocumentStorageProvider(Provider, Protocol):
    """Store privately scoped documents by internal ID."""

    async def store(
        self, document: DocumentUpload, context: ExecutionContext
    ) -> StoredDocument: ...
    async def read(
        self, document_id: UUID, context: ExecutionContext
    ) -> DocumentUpload | None: ...
    async def delete(self, document_id: UUID, context: ExecutionContext) -> None: ...
