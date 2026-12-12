"""Transactional writes for normalized vacancy observations."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database.repositories import Companies, Evidence, Jobs
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.jobs import JobPosting, JobReference
from sdk.jobs.report import JobIntelligenceReport
from sdk.observability.metrics import get_metrics


async def save_observation(
    session: AsyncSession,
    job: JobPosting,
    observations: tuple[EvidenceRecord, ...],
    *,
    listing_only: bool = False,
) -> JobPosting:
    jobs = Jobs(session)
    await jobs.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:key, 0))").bindparams(
            key=str(job.id)
        )
    )
    previous = await jobs.find(JobReference(job_id=job.id))
    if previous is None:
        job = job.model_copy(
            update={"evidence": tuple(item.reference() for item in observations)}
        )
        await jobs.save(job)
    for record in observations:
        await Evidence(session).append(record)
    if previous is not None:
        if listing_only:
            job = previous.model_copy(
                update={
                    "last_observed_at": max(
                        previous.last_observed_at or previous.first_observed_at,
                        job.last_observed_at or job.first_observed_at,
                    )
                }
            )
        elif previous.last_verified_at and (
            job.last_observed_at is not None
            and (
                not job.last_verified_at
                or job.last_observed_at < previous.last_verified_at
            )
        ):
            job = previous.model_copy(update={"last_observed_at": job.last_observed_at})
        else:
            job = job.model_copy(
                update={"first_observed_at": previous.first_observed_at}
            )
    if observations:
        job = job.model_copy(
            update={
                "evidence": tuple(
                    dict.fromkeys(
                        (previous.evidence[-200:] if previous else ())
                        + tuple(item.reference() for item in observations)
                    )
                )
            }
        )
    if previous is not None:
        await jobs.save(job)
        get_metrics().job_duplicate()
    return job


async def persist_report(
    session: AsyncSession, report: JobIntelligenceReport
) -> JobIntelligenceReport:
    evidence = Evidence(session)
    unscoped = tuple(item for item in report.evidence if item.claim.job_id is None)
    for record in unscoped:
        await evidence.append(record)
    employer = report.company.employer
    if employer:
        for item in employer.evidence:
            await evidence.require_evidence(item, supported=True)
        for relationship in employer.relationships:
            for item in relationship.evidence:
                await evidence.require_evidence(item, supported=True)
        await Companies(session).save(employer)
    job = report.job
    possible_duplicates: tuple[UUID, ...] = ()
    if job:
        if employer:
            job = job.model_copy(update={"company_id": employer.id})
        scoped = tuple(
            item for item in report.evidence if item.claim.job_id is not None
        )
        job = await save_observation(session, job, scoped)
        possible_duplicates = await Jobs(session).possible_duplicates(job)
    return report.model_copy(
        update={"job": job, "possible_duplicate_ids": possible_duplicates}
    )
