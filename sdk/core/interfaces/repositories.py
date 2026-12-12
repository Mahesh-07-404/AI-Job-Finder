"""Domain repository ports. None signifies absence on singular reads.

Implementations raise RepositoryError on operational failures and propagate task
cancellation. Append operations preserve immutable observations and revisions.
"""

from typing import Protocol
from uuid import UUID

from sdk.core.interfaces.providers import Provider
from sdk.core.models.applications import ApplicationRecord, ApplicationStatusChange
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.jobs import JobPosting, JobReference
from sdk.core.models.outreach import DraftRevision, OutreachDraft
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.core.models.reports import HiringIntelligenceReport
from sdk.core.models.research import ResearchRun
from sdk.core.models.verification import VerificationResult


class JobRepository(Protocol):
    """Resolve internal or namespaced external job references."""

    async def find(self, reference: JobReference) -> JobPosting | None: ...
    async def save(self, job: JobPosting) -> None: ...


class CompanyRepository(Protocol):
    """Store identities and find candidates by official domain."""

    async def get(self, company_id: UUID) -> CompanyIdentity | None: ...
    async def find_by_domain(self, hostname: str) -> tuple[CompanyIdentity, ...]: ...
    async def save(self, company: CompanyIdentity) -> None: ...


class RecruitmentRouteRepository(Protocol):
    """Persist published routes scoped to an organization."""

    async def list_for_company(
        self, company_id: UUID
    ) -> tuple[RecruitmentRoute, ...]: ...
    async def save(self, route: RecruitmentRoute) -> None: ...


class EvidenceRepository(Provider, Protocol):
    """Append traceable observations and resolve their IDs or claims."""

    async def get(self, record_id: UUID) -> EvidenceRecord | None: ...
    async def list_for_claim(self, claim_id: UUID) -> tuple[EvidenceRecord, ...]: ...
    async def append(self, record: EvidenceRecord) -> None: ...


class VerificationRepository(Protocol):
    """Keep immutable check observations independently of route edits."""

    async def list_for_route(
        self, route_id: UUID
    ) -> tuple[VerificationResult, ...]: ...
    async def append(self, observation: VerificationResult) -> None: ...


class ResearchRunRepository(Protocol):
    """Persist runs and guard updates against stale snapshots."""

    async def get(self, run_id: UUID) -> ResearchRun | None: ...
    async def create(self, run: ResearchRun) -> None: ...
    async def compare_and_set(
        self, expected: ResearchRun, updated: ResearchRun
    ) -> bool: ...


class ReportRepository(Protocol):
    """Store immutable reports and retrieve them by run."""

    async def list_for_run(
        self, run_id: UUID
    ) -> tuple[HiringIntelligenceReport, ...]: ...
    async def get(self, report_id: UUID) -> HiringIntelligenceReport | None: ...
    async def append(self, report: HiringIntelligenceReport) -> None: ...


class DraftRepository(Protocol):
    """Maintain draft snapshots and append versioned edits."""

    async def get(self, draft_id: UUID) -> OutreachDraft | None: ...
    async def create(self, draft: OutreachDraft) -> None: ...
    async def append_revision(self, revision: DraftRevision) -> None: ...


class ApplicationRepository(Protocol):
    """Persist user-owned applications and their manual status history."""

    async def list_for_user(self, user_id: UUID) -> tuple[ApplicationRecord, ...]: ...
    async def create(self, application: ApplicationRecord) -> None: ...
    async def append_status_change(self, change: ApplicationStatusChange) -> None: ...
