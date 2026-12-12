"""Immutable, job-scoped plans for delegated read-only research."""

from typing import Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference
from sdk.core.models.research import ResearchBudget

type Tool = Literal["collect_routes", "review_citations", "build_report"]


class PlanProposal(DomainModel):
    steps: tuple[Tool, ...]
    priority: Literal["official_application", "published_mailbox"]


class ResearchPlan(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    job_id: UUID
    company_id: UUID | None = None
    budget: ResearchBudget | None = None
    known_evidence: tuple[EvidenceReference, ...] = ()
    source_policy: Literal["stored_permitted_evidence"] = "stored_permitted_evidence"
    stop_after: Literal["reviewed_report"] = "reviewed_report"
    steps: tuple[Tool, ...]
    gaps: tuple[Literal["employer_identity", "current_routes"], ...] = ()
    revision: Literal[0, 1] = 0
    mode: Literal["deterministic", "local_model"] = "deterministic"
    priority: Literal["official_application", "published_mailbox"] = (
        "official_application"
    )
    policy_version: Literal["1"] = "1"

    @model_validator(mode="after")
    def require_review(self) -> Self:
        if self.steps != ("collect_routes", "review_citations", "build_report"):
            raise ValueError(
                "Research requires one collection, review and report step."
            )
        return self


def plan(
    job_id: UUID,
    *,
    has_employer: bool,
    company_id: UUID | None = None,
    budget: ResearchBudget | None = None,
    evidence: tuple[EvidenceReference, ...] = (),
) -> ResearchPlan:
    return ResearchPlan(
        job_id=job_id,
        company_id=company_id,
        budget=budget,
        known_evidence=evidence,
        steps=("collect_routes", "review_citations", "build_report"),
        gaps=("current_routes",)
        if has_employer
        else ("employer_identity", "current_routes"),
    )


def authorize_proposal(
    baseline: ResearchPlan,
    proposal: PlanProposal | None,
) -> ResearchPlan:
    if (
        proposal is None
        or proposal.steps != baseline.steps
        or (
            "employer_identity" in baseline.gaps
            and proposal.priority == "published_mailbox"
        )
    ):
        return baseline.model_copy(update={"revision": 1})
    return baseline.model_copy(
        update={"mode": "local_model", "priority": proposal.priority}
    )
