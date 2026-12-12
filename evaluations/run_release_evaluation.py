"""Evaluate versioned synthetic gold cases without provider or database access."""

import asyncio
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from sdk.career import draft, match
from sdk.contacts.ownership import ContactOwnership
from sdk.contacts.strict import decide
from sdk.contacts.technical import TechnicalValidation
from sdk.core.enums import EvidenceStatus
from sdk.core.models.evidence import EvidenceAssessment, EvidenceReference
from sdk.core.models.jobs import JobPosting, JobRequirements
from sdk.core.models.profiles import CandidateProfile, CandidateSkill
from sdk.core.models.verification import (
    FreshnessAssessment,
    OwnershipAssessment,
    VerificationResult,
)
from sdk.research.agent_plan import PlanProposal, authorize_proposal, plan
from sdk.research.diagnostic import FIXTURE, Proposal, diagnostic

NOW = datetime(2026, 12, 1, tzinfo=UTC)
JOB = UUID(int=1)
ROUTE = UUID(int=2)
COMPANY = UUID(int=3)
DATASET = Path(__file__).resolve().parent / "fixtures" / "m5154_gold.json"


def verification(data: dict[str, Any]) -> str:
    reference = EvidenceReference(
        record_id=UUID(int=4),
        source_id=UUID(int=5),
        job_id=JOB if data.get("vacancy") else None,
    )
    proof = EvidenceAssessment(status=EvidenceStatus.SUPPORTED, evidence=(reference,))
    assessed = NOW - timedelta(days=data.get("age_days", 0))
    owner = ContactOwnership(
        company_id=COMPANY,
        state=data["state"],
        purpose="recruitment",
        assessment=VerificationResult(
            route_id=ROUTE,
            observed_at=NOW,
            provenance=proof,
            ownership=OwnershipAssessment(status=proof.status, evidence=proof.evidence),
            freshness=FreshnessAssessment(status=proof.status, evidence=proof.evidence),
        ),
    )
    technical = TechnicalValidation.model_validate(
        {
            "route_id": ROUTE,
            "routing": data["routing"],
            "syntax_valid": True,
            "assessed_at": assessed,
            "deliverability": {
                "status": data["status"],
                "provider_id": "fixture",
                "checked_at": assessed,
            },
        }
    )
    return decide(owner, technical, NOW, JOB if data.get("vacancy") else None).outcome


def career(data: dict[str, Any]) -> dict[str, object]:
    profile = CandidateProfile(
        skills=tuple(CandidateSkill(name=name) for name in data["skills"])
    )
    job = JobPosting(
        id=JOB,
        title="Synthetic Engineer",
        first_observed_at=NOW,
        requirements=JobRequirements(skills=tuple(data["requirements"])),
    )
    result = match(job, profile)
    message = draft(job, profile, NOW, UUID(int=6))
    return {
        "score": result.score,
        "gaps": list(result.skill_gaps),
        "facts": list(message.supporting_candidate_facts),
        "recipient": message.recipient,
    }


async def evaluate(kind: str, data: dict[str, Any]) -> object:
    if kind == "verification":
        return verification(data)
    if kind == "career":
        return career(data)
    if kind == "planner":
        baseline = plan(JOB, has_employer=data["employer"])
        proposal = PlanProposal.model_validate(
            {
                "steps": data["steps"],
                "priority": data["priority"],
            }
        )
        return authorize_proposal(baseline, proposal).mode
    if kind == "agent":
        proposals = iter(data["proposals"])

        async def propose(_read: bool) -> Proposal | None:
            tool = next(proposals, None)
            if tool is None:
                return None
            return Proposal(tool=tool, resource=JOB if data.get("foreign") else FIXTURE)

        return (await diagnostic(propose)).state
    raise ValueError(f"Unknown evaluation group {kind!r}.")


async def run() -> bool:
    suite = json.loads(DATASET.read_text(encoding="utf-8"))
    rows = suite["rows"]
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Evaluation IDs must be present and unique.")
    passed: Counter[str] = Counter()
    totals: Counter[str] = Counter()
    failures = []
    for row in rows:
        kind = row["kind"]
        totals[kind] += 1
        result = await evaluate(kind, row["input"])
        if result == row["expected"]:
            passed[kind] += 1
        else:
            failures.append(
                {"id": row["id"], "actual": result, "expected": row["expected"]}
            )
    print(
        json.dumps(
            {
                "version": suite["version"],
                "mode": "synthetic_no_network",
                "groups": {
                    name: {"total": total, "passed": passed[name]}
                    for name, total in totals.items()
                },
                "failures": failures,
            },
            indent=2,
        )
    )
    return not failures


if __name__ == "__main__":
    raise SystemExit(0 if asyncio.run(run()) else 1)
