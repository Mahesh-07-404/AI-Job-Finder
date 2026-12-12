from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import HttpUrl, ValidationError

from providers.jobs.greenhouse_board import normalize
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    SourcePermission,
    SourceType,
)
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.research.agent_plan import PlanProposal, ResearchPlan, authorize_proposal, plan
from sdk.research.agent_review import Finding, review


def test_plan_identifies_gaps_and_denies_bypassing_review() -> None:
    job = uuid4()
    planned = plan(job, has_employer=False)
    assert planned.job_id == job and "employer_identity" in planned.gaps
    with pytest.raises(ValidationError):
        ResearchPlan(job_id=job, steps=("collect_routes", "build_report"))


def test_model_priority_cannot_reorder_work_or_override_missing_employer_scope() -> (
    None
):
    baseline = plan(uuid4(), has_employer=False)
    reordered = PlanProposal(
        steps=("build_report", "collect_routes", "review_citations"),
        priority="official_application",
    )
    mailbox = PlanProposal(steps=baseline.steps, priority="published_mailbox")
    assert authorize_proposal(baseline, reordered).revision == 1
    assert authorize_proposal(baseline, mailbox).mode == "deterministic"
    assert (
        authorize_proposal(plan(uuid4(), has_employer=True), mailbox).mode
        == "local_model"
    )


def test_review_rejects_wrong_scope_wrong_claim_and_stale_evidence() -> None:
    now = datetime.now(UTC)
    job, company, route_id = uuid4(), uuid4(), uuid4()
    url = HttpUrl("https://example.org/apply")
    record = EvidenceRecord(
        claim=EvidenceClaim(
            category=ClaimCategory.RECRUITMENT_ROUTE,
            statement=f"Official application URL: {url}",
            subject_id=route_id,
            job_id=job,
        ),
        source=EvidenceSource(
            source_type=SourceType.OFFICIAL_SITE,
            url=url,
            retrieved_at=now,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        locator="html:apply",
        observed_at=now,
        status=EvidenceStatus.SUPPORTED,
    )
    route = RecruitmentRoute(
        id=route_id,
        company_id=company,
        job_id=job,
        route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
        url=url,
        evidence=(record.reference(),),
    )
    finding = Finding(route_id=route.id, citations=route.evidence)
    assert review(finding, route, (record,), job, company, now).accepted
    assert not review(finding, route, (record,), job, uuid4(), now).accepted
    assert not review(
        finding, route, (record,), job, company, now + timedelta(days=31)
    ).accepted
    forged = record.model_copy(
        update={
            "claim": record.claim.model_copy(
                update={"statement": "An unrelated claim."}
            ),
        }
    )
    assert not review(finding, route, (forged,), job, company, now).accepted
    conflict = record.model_copy(update={"status": EvidenceStatus.CONFLICTING})
    assert (
        review(finding, route, (record, conflict), job, company, now).reason
        == "contradictory_evidence"
    )


def test_greenhouse_deduplicates_and_enforces_exact_board_scope() -> None:
    now = datetime.now(UTC)
    row = {
        "id": 123,
        "internal_job_id": 456,
        "title": "Engineer",
        "absolute_url": "https://boards.greenhouse.io/approved/jobs/123",
    }
    batch = normalize(
        {
            "jobs": [
                row,
                row,
                {**row, "id": 456},
                {**row, "absolute_url": "https://boards.greenhouse.io/other/jobs/123"},
                {**row, "internal_job_id": None},
            ]
        },
        "approved",
        10,
        now,
    )
    assert batch.observed == 5 and batch.omitted == 4
    assert [posting.title for posting in batch.listings] == ["Engineer"]
    assert (
        batch.listings[0].id
        == normalize({"jobs": [row]}, "approved", 1, now).listings[0].id
    )
