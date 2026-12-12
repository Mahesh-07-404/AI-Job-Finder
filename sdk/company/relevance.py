"""Explain eligibility and score one evidenced route at a time."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from sdk.company.responsibility import Responsibility
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference

type Weight = Annotated[int, Field(ge=1, le=60)]


class RelevanceWeights(DomainModel):
    employer: Weight = 25
    vacancy: Weight = 30
    responsibility: Weight = 20
    department: Weight = 10
    evidence: Weight = 10
    freshness: Weight = 5

    def points(self) -> dict[str, int]:
        return {
            "employer": self.employer,
            "vacancy": self.vacancy,
            "responsibility": self.responsibility,
            "department": self.department,
            "evidence": self.evidence,
            "freshness": self.freshness,
        }

    @model_validator(mode="after")
    def total(self) -> Self:
        if sum(self.points().values()) != 100:
            raise ValueError("Relevance weights must total 100.")
        return self


class Relevance(DomainModel):
    route_id: UUID
    category: Literal[
        "direct_vacancy",
        "department_recruitment",
        "official_team",
        "general_recruitment",
        "application_fallback",
        "insufficient_evidence",
        "ineligible",
    ]
    eligible: bool
    score: int | None = None
    factors: dict[str, int] = {}
    weights: RelevanceWeights = Field(default_factory=RelevanceWeights)
    missing_factors: tuple[str, ...] = ()
    evidence: tuple[EvidenceReference, ...] = ()
    contradictions: tuple[EvidenceReference, ...] = ()
    explanation: tuple[str, ...]
    scoring_version: str = "1"


def relevance(
    assessment: Responsibility,
    *,
    department_matches: bool = False,
    weights: RelevanceWeights | None = None,
) -> Relevance:
    if not assessment.eligible or not assessment.evidence or assessment.contradictions:
        insufficient = not assessment.eligibility_blocked
        return Relevance(
            route_id=assessment.route_id,
            category="insufficient_evidence" if insufficient else "ineligible",
            eligible=False,
            evidence=assessment.evidence,
            contradictions=assessment.contradictions,
            explanation=assessment.limitations
            or ("The route did not pass the evidence gate.",),
        )
    weights = weights or RelevanceWeights()
    factors = weights.points()
    if not assessment.vacancy_scoped:
        factors.pop("vacancy")
    if not (department_matches and assessment.department_scoped):
        factors.pop("department")
    category: Literal[
        "direct_vacancy",
        "department_recruitment",
        "official_team",
        "general_recruitment",
        "application_fallback",
    ]
    if assessment.vacancy_scoped and assessment.role in {
        "vacancy_recruitment",
        "vacancy_hiring",
    }:
        category = "direct_vacancy"
    elif assessment.role == "official_application":
        category = "application_fallback"
        factors.pop("responsibility")
    elif assessment.department_scoped and department_matches:
        category = "department_recruitment"
    elif assessment.role in {
        "talent_acquisition",
        "hr_recruitment",
        "authorized_agency",
    }:
        category = "official_team"
    else:
        category = "general_recruitment"
    return Relevance(
        route_id=assessment.route_id,
        category=category,
        eligible=True,
        score=sum(factors.values()),
        factors=factors,
        weights=weights,
        missing_factors=tuple(name for name in weights.points() if name not in factors),
        evidence=assessment.evidence,
        explanation=("Score reflects documented route relevance.",),
    )
