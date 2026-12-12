from datetime import UTC, datetime
from uuid import uuid4

from pydantic import HttpUrl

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
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import JobPosting
from sdk.core.models.recruitment import RecruitmentRoute


def test_only_current_exact_official_route_claim_passes_gate() -> None:
    now = datetime.now(UTC)
    company_id, route_id = uuid4(), uuid4()
    company = CompanyProfile(
        company_id=company_id,
        observed_name="Fiction",
        official_domains=("example.org",),
        status="confirmed_scope",
        assessed_at=now,
    )
    job = JobPosting(title="Engineer", company_id=company_id, first_observed_at=now)
    url = HttpUrl("https://example.org/apply")
    record = EvidenceRecord(
        claim=EvidenceClaim(
            category=ClaimCategory.RECRUITMENT_ROUTE,
            subject_id=route_id,
            job_id=job.id,
            statement=f"Official application URL: {url}",
        ),
        source=EvidenceSource(
            url=HttpUrl("https://example.org/vacancy"),
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=now,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        locator="job:apply",
        observed_at=now,
        status=EvidenceStatus.SUPPORTED,
    )
    route = RecruitmentRoute(
        id=route_id,
        company_id=company_id,
        job_id=job.id,
        url=url,
        route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
        evidence=(record.reference(),),
    )
    valid = relevance(assess_responsibility(job, company, route, (record,), now))
    assert valid.category == "application_fallback" and valid.eligible and valid.score
    wrong = route.model_copy(update={"url": HttpUrl("https://example.org/private")})
    invalid = relevance(assess_responsibility(job, company, wrong, (record,), now))
    assert not invalid.eligible and invalid.score is None
