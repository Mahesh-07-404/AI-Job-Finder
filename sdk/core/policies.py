"""Policy decisions and typed ports for future deterministic enforcement."""

from enum import StrEnum
from typing import Protocol

from sdk.core.context import ExecutionContext
from sdk.core.interfaces.providers import ContentRequest
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord, EvidenceReference
from sdk.core.models.outreach import DraftExport, DraftRequest, OutreachDraft
from sdk.core.models.profiles import CandidateProfile
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.core.models.research import ResearchUsage


class PolicyOutcome(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ABSTAIN = "abstain"
    REQUIRE_REVIEW = "require_review"


class PolicyReason(StrEnum):
    PERMITTED_SCOPE = "permitted_scope"
    RESTRICTED_SOURCE = "restricted_source"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    UNSUPPORTED_CONTACT = "unsupported_contact"
    BUDGET_LIMIT = "budget_limit"
    PERSONAL_DATA_EXCLUDED = "personal_data_excluded"
    DRAFT_ONLY = "draft_only"


class PolicyDecision(DomainModel):
    outcome: PolicyOutcome
    reason: PolicyReason
    evidence: tuple[EvidenceReference, ...] = ()


class Policy[T](Protocol):
    """Evaluate supplied facts synchronously without side effects."""

    def evaluate(self, subject: T, context: ExecutionContext) -> PolicyDecision: ...


type SourceAccessPolicy = Policy[ContentRequest]
type RecruitmentContactPolicy = Policy[RecruitmentRoute]
type EvidenceRequirementPolicy = Policy[EvidenceRecord]
type ResearchBudgetPolicy = Policy[ResearchUsage]
type DataMinimizationPolicy = Policy[CandidateProfile]
type DraftOnlyPolicy = Policy[DraftRequest | OutreachDraft | DraftExport]
