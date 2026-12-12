"""Durable research commands refer to internal records, never provider URLs."""

from typing import Literal
from uuid import UUID

from sdk.career import CareerDraftType
from sdk.company.entity_resolution import EntityMatch
from sdk.company.hiring_graph import HiringGraph
from sdk.company.intelligence import CompanyProfile
from sdk.company.relevance import Relevance
from sdk.company.responsibility import Responsibility
from sdk.company.route_ranking import Ranking
from sdk.contacts.ownership import ContactOwnership
from sdk.contacts.strict import StrictDecision
from sdk.contacts.technical import TechnicalValidation
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.reports import HiringIntelligenceReport
from sdk.evidence.assessment import ClaimAssessment
from sdk.jobs.classification import RoleClassificationResult
from sdk.jobs.source_sync import SourceSync
from sdk.research.agent_review import FindingReview
from sdk.research.diagnostic import DiagnosticResult
from sdk.storage.models import DocumentAsset

type Objective = Literal[
    "classify_job",
    "research_company",
    "process_document",
    "assess_claim",
    "resolve_company",
    "resolve_job",
    "index_document",
    "company_intelligence",
    "recruitment_responsibility",
    "hiring_relevance",
    "hiring_intelligence",
    "hiring_graph",
    "recruitment_rank",
    "recruitment_discover",
    "contact_ownership",
    "recruitment_intelligence",
    "technical_validation",
    "contact_report",
    "agent_diagnostic",
    "agent_research",
    "source_sync",
    "discover_jobs",
    "resume_review",
    "career_match",
    "career_draft",
]


class ResearchInput(DomainModel):
    objective: Objective
    subject_id: UUID
    candidate_id: UUID | None = None
    force_reindex: bool = False
    automated: bool = False
    draft_type: CareerDraftType | None = None


class KnowledgeReference(DomainModel):
    document_id: UUID
    chunk_id: UUID
    locator: str
    content_hash: str


class ResearchReport(DomainModel):
    status: Literal["complete", "partial", "unavailable"]
    objective: Objective
    subject_id: UUID
    classification: RoleClassificationResult | None = None
    matches: tuple[EntityMatch, ...] = ()
    canonical_entity_id: UUID | None = None
    company_profile: CompanyProfile | None = None
    responsibilities: tuple[Responsibility, ...] = ()
    graph: HiringGraph | None = None
    ranking: Ranking | None = None
    contact_ownership: tuple[ContactOwnership, ...] = ()
    agent_reviews: tuple[FindingReview, ...] = ()
    source_sync: SourceSync | None = None
    career_artifact_id: UUID | None = None
    diagnostic: DiagnosticResult | None = None
    technical_validation: TechnicalValidation | None = None
    contact_report: HiringIntelligenceReport | None = None
    strict_decisions: tuple[StrictDecision, ...] = ()
    discovery_status: str | None = None
    relevance: tuple[Relevance, ...] = ()
    indexed_chunks: int = 0
    knowledge_references: tuple[KnowledgeReference, ...] = ()
    embedding_model: str | None = None
    assessment: ClaimAssessment | None = None
    document: DocumentAsset | None = None
    document_locators: tuple[str, ...] = ()
    page_count: int | None = None
    evidence: tuple[EvidenceRecord, ...] = ()
    candidates_considered: int = 0
    requests_consumed: int = 0
    search_requests: int = 0
    source_bytes: int = 0
    documents_processed: int = 0
    pages_processed: int = 0
    elapsed_milliseconds: int = 0
    limitations: tuple[str, ...] = ()
