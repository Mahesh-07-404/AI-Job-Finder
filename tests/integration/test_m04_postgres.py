"""Opt-in suite for the disposable loopback database created by the test runner."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import HttpUrl

from apps.config import load_settings
from database.connection import Database, database_loop
from database.errors import DuplicateRecordError, IntegrityConstraintError
from sdk.core import (
    ApplicationRecord,
    ApplicationStatus,
    ApplicationStatusChange,
    CompanyIdentity,
    DraftRevision,
    DraftType,
    EvidenceClaim,
    EvidenceRecord,
    EvidenceReference,
    EvidenceSource,
    HiringIntelligenceReport,
    JobInput,
    JobPosting,
    JobReference,
    JobSource,
    OutreachDraft,
    RecruitmentRoute,
    ReportLimitation,
    ReportStatus,
    ResearchBudget,
    ResearchRequest,
    ResearchRun,
    SourcePolicy,
    VerificationResult,
)
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    ResearchState,
    SourcePermission,
    SourceType,
)
from sdk.storage.models import DocumentAsset

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(
    not PORT, reason="run scripts/test_m04_database.py for isolated PostgreSQL"
)


def test_runtime_transactions_and_persistence() -> None:
    assert PORT and PORT.isdigit()
    settings = load_settings(
        env_file=None,
        environ={
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
        },
    )
    asyncio.run(exercise(Database(settings)), loop_factory=database_loop)


async def exercise(db: Database) -> None:
    at = datetime.now(UTC)
    company = CompanyIdentity(official_name="Example Technologies")
    job = JobPosting(
        title="SOC Analyst",
        first_observed_at=at,
        company_id=company.id,
        source=JobSource.ATS,
        external_id=str(uuid4()),
    )
    route_id = uuid4()
    evidence = EvidenceRecord(
        claim=EvidenceClaim(
            subject_id=route_id,
            job_id=job.id,
            category=ClaimCategory.RECRUITMENT_ROUTE,
            statement="Official application.",
        ),
        source=EvidenceSource(
            source_type=SourceType.OFFICIAL_SITE,
            url=HttpUrl("https://example.com/careers"),
            retrieved_at=at,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        locator="Careers",
        observed_at=at,
        status=EvidenceStatus.SUPPORTED,
    )
    fallback = HttpUrl("https://example.com/careers")
    route = RecruitmentRoute(
        id=route_id,
        company_id=company.id,
        job_id=job.id,
        url=fallback,
        route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
        evidence=(evidence.reference(),),
    )
    run = ResearchRun(
        request=ResearchRequest(
            job_input=JobInput(description="SOC Analyst"),
            budget=ResearchBudget(
                max_requests=2, max_sources=1, max_tokens=100, max_duration_seconds=10
            ),
        ),
        created_at=at,
    )
    user = uuid4()
    document_id = uuid4()
    asset = DocumentAsset(
        id=document_id,
        owner_id=user,
        bucket="private",
        object_key=f"{user}/{document_id}",
        media_type="text/plain",
        size_bytes=7,
        content_hash="a" * 64,
        created_at=at,
    )
    draft = OutreachDraft(
        draft_type=DraftType.FOLLOW_UP,
        job_id=job.id,
        body="Fixture",
        created_at=at,
        updated_at=at,
    )
    application = ApplicationRecord(
        user_id=user, job_id=job.id, created_at=at, updated_at=at
    )
    try:
        assert await db.status() == "connected"
        async with db.unit_of_work() as tx:
            seeded = await tx.reports.get(UUID("00000000-0000-4000-8000-000000000010"))
            assert seeded and seeded.recruitment_routes[0].url == fallback
        with pytest.raises(IntegrityConstraintError):
            async with db.unit_of_work() as tx:
                await tx.companies.save(company)
                await tx.jobs.save(job)
                unsupported = route.model_copy(
                    update={
                        "evidence": (
                            EvidenceReference(record_id=uuid4(), source_id=uuid4()),
                        )
                    }
                )
                await tx.routes.save(unsupported)
                await tx.commit()
        async with db.unit_of_work() as tx:
            assert await tx.jobs.find(JobReference(job_id=job.id)) is None
        async with db.unit_of_work() as tx:
            await tx.companies.save(company)
            await tx.jobs.save(job)
            await tx.jobs.save(job.model_copy(update={"title": "Security Analyst"}))
            await tx.evidence.append(evidence)
            await tx.routes.save(route)
            for _ in range(2):
                await tx.verification.append(
                    VerificationResult(route_id=route.id, observed_at=at)
                )
            await tx.runs.create(run)
            report = HiringIntelligenceReport(
                run_id=run.id,
                created_at=at,
                status=ReportStatus.PARTIAL,
                job=job,
                recruitment_routes=(route,),
                evidence=(evidence.reference(),),
                official_application_fallback=fallback,
                limitations=(
                    ReportLimitation(
                        code="no_contact", description="No published email."
                    ),
                ),
            )
            await tx.reports.append(report)
            await tx.reports.append(
                HiringIntelligenceReport(
                    run_id=run.id,
                    created_at=at,
                    status=ReportStatus.NOT_FOUND,
                )
            )
            await tx.drafts.create(draft)
            await tx.drafts.append_revision(
                DraftRevision(
                    draft_id=draft.id,
                    revision=2,
                    body="Edited",
                    revised_at=at,
                )
            )
            await tx.applications.create(application)
            await tx.documents.create(asset)
            await tx.applications.append_status_change(
                ApplicationStatusChange(
                    application_id=application.id,
                    actor_user_id=user,
                    previous_status=ApplicationStatus.SAVED,
                    status=ApplicationStatus.APPLIED_MANUALLY,
                    changed_at=at,
                )
            )
            await tx.commit()
        async with db.unit_of_work() as tx:
            assert (await tx.jobs.versions(job.id, limit=1)) == (job,)
            assert len(await tx.verification.list_for_route(route.id)) == 2
            assert await tx.reports.get(report.id) == report
            assert len(await tx.reports.list_for_run(run.id)) == 2
            assert (await tx.applications.list_for_user(user))[
                0
            ].status == ApplicationStatus.APPLIED_MANUALLY
            saved = await tx.drafts.get(draft.id)
            assert saved and saved.body == "Edited"
            assert await tx.documents.get(document_id, user) == asset
            assert await tx.documents.get(document_id, uuid4()) is None
        with pytest.raises(DuplicateRecordError):
            async with db.unit_of_work() as tx:
                await tx.jobs.save(job.model_copy(update={"id": uuid4()}))
        updated = run.model_copy(
            update={"state": ResearchState.RUNNING, "started_at": at}
        )

        async def apply_update() -> bool:
            async with db.unit_of_work() as tx:
                changed = await tx.runs.compare_and_set(run, updated)
                await tx.commit()
                return changed

        assert sorted(await asyncio.gather(apply_update(), apply_update())) == [
            False,
            True,
        ]
    finally:
        await db.close()
