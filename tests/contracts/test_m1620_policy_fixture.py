"""Fictional entity and recruitment eligibility checks."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import HttpUrl

from sdk.company.entity_resolution import companies
from sdk.company.intelligence import CompanyProfile
from sdk.company.relevance import relevance
from sdk.company.responsibility import assess_responsibility
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    SourcePermission,
    SourceType,
)
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import JobPosting
from sdk.core.models.recruitment import RecruitmentRoute

FIXTURE = Path(__file__).resolve().parents[2] / "evaluations/fixtures/m1620_policy.json"
DATA = json.loads(FIXTURE.read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 11, tzinfo=UTC)


@pytest.mark.parametrize("row", DATA["entity"])
def test_company_name_cases(row: dict[str, str]) -> None:
    match = companies(
        CompanyIdentity(official_name=row["left"]),
        CompanyIdentity(official_name=row["right"]),
        (),
        NOW,
    )
    assert match.decision == row["expected"]


@pytest.mark.parametrize(
    "row", DATA["route"], ids=[item["case"] for item in DATA["route"]]
)
def test_route_eligibility_and_no_score_when_gates_fail(row: dict[str, str]) -> None:
    scenario = row["case"]
    employer, route_id = uuid4(), uuid4()
    posting = JobPosting(
        title="Synthetic engineer",
        first_observed_at=NOW,
        company_id=uuid4() if scenario == "wrong_employer" else employer,
    )
    identity = CompanyProfile(
        company_id=employer,
        observed_name="Synthetic",
        status="confirmed_scope",
        official_domains=("example.org",),
        assessed_at=NOW,
    )
    at = NOW - timedelta(days=31) if scenario == "stale" else NOW
    published_by = "example.net" if scenario == "unrelated_host" else "example.org"
    source = EvidenceSource(
        url=HttpUrl(f"https://{published_by}/careers"),
        source_type=SourceType.OFFICIAL_SITE,
        retrieved_at=at,
        policy=SourcePolicy(permission=SourcePermission.PERMITTED),
    )
    destination = HttpUrl("https://example.org/apply")
    statement = (
        f"Official application URL: {destination}"
        if scenario != "wrong_intent"
        else f"Office contact: {destination}"
    )
    job_scope = uuid4() if scenario == "wrong_vacancy" else posting.id
    proof = EvidenceRecord(
        claim=EvidenceClaim(
            category=ClaimCategory.RECRUITMENT_ROUTE,
            subject_id=route_id,
            statement=statement,
            job_id=job_scope,
        ),
        source=source,
        locator="html:application",
        observed_at=at,
        status=EvidenceStatus.SUPPORTED,
    )
    route = RecruitmentRoute(
        id=route_id,
        company_id=employer,
        route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
        job_id=job_scope,
        url=destination,
        evidence=(proof.reference(),),
    )
    result = relevance(assess_responsibility(posting, identity, route, (proof,), NOW))
    assert result.category == row["expected"]
    assert (result.score is not None and result.eligible) == (scenario == "fresh_exact")
