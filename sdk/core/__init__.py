"""Public domain SDK models and shared contracts."""

from sdk.core.context import (
    ExecutionContext,
)
from sdk.core.enums import (
    ApplicationStatus,
    DeliverabilityStatus,
    DraftStatus,
    DraftType,
    JobSource,
    RecruitmentResponsibility,
    ReportStatus,
    ResearchStage,
)
from sdk.core.errors import (
    ErrorDetail,
    HiringIntelligenceError,
)
from sdk.core.events import (
    DomainEvent,
    EventEnvelope,
)
from sdk.core.models.applications import (
    ApplicationRecord,
    ApplicationStatusChange,
)
from sdk.core.models.companies import (
    CompanyDomain,
    CompanyIdentity,
    CompanyRelationship,
    CompanyResolutionResult,
    Department,
)
from sdk.core.models.evidence import (
    EvidenceAssessment,
    EvidenceClaim,
    EvidenceRecord,
    EvidenceReference,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import (
    JobExtractionResult,
    JobInput,
    JobLocation,
    JobPosting,
    JobReference,
    JobRequirements,
    SalaryRange,
)
from sdk.core.models.outreach import (
    DraftExport,
    DraftRequest,
    DraftRevision,
    OutreachDraft,
)
from sdk.core.models.profiles import (
    CandidateEducation,
    CandidateExperience,
    CandidateProfile,
    CandidateSkill,
    JobPreferences,
)
from sdk.core.models.recruitment import (
    HiringRelationship,
    RecruitmentFindings,
    RecruitmentResearchResult,
    RecruitmentRoute,
)
from sdk.core.models.reports import (
    HiringIntelligenceReport,
    ReportLimitation,
    ReportSummary,
)
from sdk.core.models.research import (
    ResearchBudget,
    ResearchOutput,
    ResearchProgress,
    ResearchRequest,
    ResearchResult,
    ResearchRun,
    ResearchUsage,
)
from sdk.core.models.verification import (
    DeliverabilityAssessment,
    EmailVerificationRequest,
    FreshnessAssessment,
    HiringRelevanceAssessment,
    OwnershipAssessment,
    VerificationRequest,
    VerificationResult,
)
from sdk.core.results import (
    Failure,
    NotFound,
    Partial,
    Result,
    Success,
)
from sdk.core.version import (
    EVENT_VERSION,
    PROVIDER_CONTRACT_VERSION,
    SCHEMA_VERSION,
    SDK_VERSION,
)

__all__ = [
    "ApplicationRecord",
    "ApplicationStatus",
    "ApplicationStatusChange",
    "CandidateEducation",
    "CandidateExperience",
    "CandidateProfile",
    "CandidateSkill",
    "CompanyDomain",
    "CompanyIdentity",
    "CompanyRelationship",
    "CompanyResolutionResult",
    "DeliverabilityAssessment",
    "DeliverabilityStatus",
    "EmailVerificationRequest",
    "Department",
    "DomainEvent",
    "DraftExport",
    "DraftRequest",
    "DraftRevision",
    "DraftStatus",
    "DraftType",
    "EVENT_VERSION",
    "ErrorDetail",
    "EventEnvelope",
    "EvidenceAssessment",
    "EvidenceClaim",
    "EvidenceRecord",
    "EvidenceReference",
    "EvidenceSource",
    "ExecutionContext",
    "Failure",
    "FreshnessAssessment",
    "HiringIntelligenceError",
    "HiringIntelligenceReport",
    "HiringRelationship",
    "HiringRelevanceAssessment",
    "JobExtractionResult",
    "JobInput",
    "JobLocation",
    "JobPosting",
    "JobPreferences",
    "JobReference",
    "JobRequirements",
    "JobSource",
    "NotFound",
    "OutreachDraft",
    "OwnershipAssessment",
    "PROVIDER_CONTRACT_VERSION",
    "Partial",
    "RecruitmentFindings",
    "RecruitmentResearchResult",
    "RecruitmentResponsibility",
    "RecruitmentRoute",
    "ReportLimitation",
    "ReportStatus",
    "ReportSummary",
    "ResearchBudget",
    "ResearchOutput",
    "ResearchProgress",
    "ResearchRequest",
    "ResearchResult",
    "ResearchRun",
    "ResearchStage",
    "ResearchUsage",
    "Result",
    "SCHEMA_VERSION",
    "SDK_VERSION",
    "SalaryRange",
    "SourcePolicy",
    "Success",
    "VerificationRequest",
    "VerificationResult",
]
