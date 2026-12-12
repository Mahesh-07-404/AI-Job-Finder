from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import HttpUrl, ValidationError

from sdk.core import (
    DeliverabilityAssessment,
    DeliverabilityStatus,
    EmailVerificationRequest,
    EvidenceAssessment,
    EvidenceClaim,
    EvidenceRecord,
    EvidenceReference,
    EvidenceSource,
    HiringIntelligenceReport,
    HiringRelationship,
    HiringRelevanceAssessment,
    JobPosting,
    OwnershipAssessment,
    RecruitmentResponsibility,
    RecruitmentRoute,
    ReportLimitation,
    ReportStatus,
    SourcePolicy,
    VerificationResult,
)
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    SourcePermission,
    SourceType,
)
from sdk.core.errors import ProviderTimeoutError

NOW = datetime(2026, 12, 10, 7, tzinfo=UTC)


@pytest.fixture
def observation() -> EvidenceRecord:
    return EvidenceRecord(
        claim=EvidenceClaim(
            category=ClaimCategory.RECRUITMENT_ROUTE,
            statement="A published recruiting mailbox.",
            subject_id=uuid4(),
            job_id=uuid4(),
        ),
        source=EvidenceSource(
            url=HttpUrl("https://example.com/careers"),
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=NOW,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        observed_at=NOW,
        status=EvidenceStatus.SUPPORTED,
        locator="Recruitment section",
    )


def test_evidence_is_immutable_and_claim_refs_are_traceable(
    observation: EvidenceRecord,
) -> None:
    reference = observation.reference()
    assert reference.record_id == observation.id
    assert reference.source_id == observation.source.id
    assert reference.job_id == observation.claim.job_id
    assert (
        EvidenceRecord.model_validate_json(observation.model_dump_json()) == observation
    )
    with pytest.raises(ValidationError):
        observation.status = EvidenceStatus.STALE
    with pytest.raises(ValidationError):
        EvidenceRecord.model_validate(observation.model_dump() | {"locator": None})
    with pytest.raises(ValidationError):
        EvidenceRecord.model_validate(
            observation.model_dump() | {"contradictions": [reference.model_dump()]},
        )
    with pytest.raises(ValidationError):
        EvidenceAssessment(status=EvidenceStatus.CONFLICTING)
    assert (
        EvidenceAssessment(
            status=EvidenceStatus.CONFLICTING,
            contradictions=(reference,),
        ).status
        == EvidenceStatus.CONFLICTING
    )


def test_vacancy_claim_needs_matching_job_scope(observation: EvidenceRecord) -> None:
    ref = observation.reference()
    assert ref.job_id is not None
    kind = RecruitmentResponsibility.CONFIRMED_VACANCY_HIRING_MANAGER
    link = HiringRelationship(
        route_id=uuid4(),
        job_id=ref.job_id,
        responsibility=kind,
        evidence=(ref,),
    )
    assert link.job_id == ref.job_id
    with pytest.raises(ValidationError):
        HiringRelationship(
            route_id=uuid4(), job_id=uuid4(), responsibility=kind, evidence=(ref,)
        )
    with pytest.raises(ValidationError):
        HiringRelevanceAssessment(
            job_id=ref.job_id,
            responsibility=kind,
            status=EvidenceStatus.UNKNOWN,
        )


@pytest.fixture
def route(observation: EvidenceRecord) -> RecruitmentRoute:
    return RecruitmentRoute(
        company_id=uuid4(),
        route_type=RecruitmentRouteType.RECRUITMENT_TEAM_EMAIL,
        email="careers@example.com",
        publication="published_for_recruitment",
        evidence=(observation.reference(),),
    )


def test_route_requires_publication_and_evidence(route: RecruitmentRoute) -> None:
    for fields in ({"email": "bad@"}, {"publication": None}, {"evidence": ()}):
        with pytest.raises(ValidationError):
            RecruitmentRoute.model_validate(route.model_dump() | fields)
    assert EmailVerificationRequest(route=route).route == route
    application_url = RecruitmentRoute(
        company_id=route.company_id,
        route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
        url=HttpUrl("https://example.com/careers"),
        evidence=route.evidence,
    )
    with pytest.raises(ValidationError):
        EmailVerificationRequest(route=application_url)


@pytest.mark.parametrize(
    "status",
    [
        DeliverabilityStatus.VALID,
        DeliverabilityStatus.INVALID,
        DeliverabilityStatus.ACCEPT_ALL,
        DeliverabilityStatus.UNKNOWN,
        DeliverabilityStatus.PROVIDER_UNAVAILABLE,
    ],
)
def test_technical_status_never_confirms_recruitment_ownership(
    route: RecruitmentRoute,
    status: DeliverabilityStatus,
) -> None:
    assessment = VerificationResult(
        route_id=route.id,
        observed_at=NOW,
        deliverability=DeliverabilityAssessment(
            status=status, provider_id="fixture", checked_at=NOW
        ),
    )
    assert not assessment.has_supported_ownership
    assert assessment.relevance.responsibility == RecruitmentResponsibility.UNKNOWN
    assert assessment.freshness.status == EvidenceStatus.UNKNOWN
    with pytest.raises(ValidationError):
        HiringIntelligenceReport(
            status=ReportStatus.COMPLETED,
            run_id=uuid4(),
            created_at=NOW,
            recruitment_routes=(route,),
            verification=(assessment,),
        )


def test_report_email_requires_matching_provenance_and_supported_ownership(
    route: RecruitmentRoute,
) -> None:
    provenance = EvidenceAssessment(
        status=EvidenceStatus.SUPPORTED, evidence=route.evidence
    )
    ownership = OwnershipAssessment(
        status=EvidenceStatus.SUPPORTED, evidence=route.evidence
    )
    verification = VerificationResult(
        route_id=route.id,
        observed_at=NOW,
        provenance=provenance,
        ownership=ownership,
    )
    report = HiringIntelligenceReport(
        status=ReportStatus.COMPLETED,
        run_id=uuid4(),
        created_at=NOW,
        job=JobPosting(title="Example engineer", first_observed_at=NOW),
        recruitment_routes=(route,),
        verification=(verification,),
    )
    wire = report.model_dump(mode="json")
    assert "routes" not in wire and "verified_contacts" not in wire
    assert "recruitment_routes" in wire
    assert verification.deliverability.status == DeliverabilityStatus.NOT_CHECKED
    assert (
        HiringIntelligenceReport.model_validate_json(report.model_dump_json()) == report
    )

    conflicting = OwnershipAssessment(
        status=EvidenceStatus.CONFLICTING,
        contradictions=(EvidenceReference(record_id=uuid4(), source_id=uuid4()),),
    )
    conflict_snapshot = VerificationResult(
        route_id=route.id,
        observed_at=NOW,
        provenance=provenance,
        ownership=conflicting,
    )
    with pytest.raises(ValidationError):
        HiringIntelligenceReport.model_validate(
            report.model_dump() | {"verification": (conflict_snapshot,)}
        )


def test_report_can_abstain_and_provide_a_fallback() -> None:
    report = HiringIntelligenceReport(
        run_id=uuid4(),
        status=ReportStatus.NOT_FOUND,
        created_at=NOW,
        official_application_fallback=HttpUrl("https://example.com/careers/123"),
    )
    assert report.recruitment_routes == ()
    assert report.error is None
    with pytest.raises(ValidationError):
        HiringIntelligenceReport(
            run_id=uuid4(), status=ReportStatus.PARTIAL, created_at=NOW
        )
    partial = HiringIntelligenceReport(
        run_id=uuid4(),
        status=ReportStatus.PARTIAL,
        created_at=NOW,
        limitations=(
            ReportLimitation(
                code="source_unavailable", description="Source unavailable."
            ),
        ),
    )
    assert partial.error is None
    failed = HiringIntelligenceReport(
        run_id=uuid4(),
        status=ReportStatus.FAILED,
        created_at=NOW,
        error=ProviderTimeoutError().detail,
    )
    assert failed.error and failed.error.retryable
