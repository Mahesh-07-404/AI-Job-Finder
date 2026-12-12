"""Manual application records and follow-up draft generation."""

from typing import Annotated
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from apps.auth import UserService, require_job
from apps.research_api import RequestKey
from database.application_management import ApplicationManagement, public_listing
from database.career import CareerRecords
from database.repositories import Applications
from sdk.application_management import (
    ApplicationDetails,
    FollowUp,
    StatusUpdate,
    followup,
    followup_draft,
)
from sdk.career import CareerArtifact
from sdk.core.models.applications import ApplicationRecord, ApplicationStatusChange
from sdk.core.models.jobs import JobPosting, JobReference
from sdk.core.models.outreach import OutreachDraft


def application_tracking(service: UserService) -> None:
    if not service.settings.features.application_tracking:
        raise HTTPException(404)


router = APIRouter(
    prefix="/v1/applications",
    tags=["applications"],
    dependencies=[Depends(application_tracking)],
)


@router.get("/summary")
async def summary(service: UserService) -> dict[str, int]:
    async with service.db.workflow_transaction() as repo:
        await ApplicationManagement(repo).scope(service.owner_id)
        rows = await repo.rows(
            "select status,count(*) as total from hiring.applications group by status"
        )
    return {row["status"]: row["total"] for row in rows}


@router.get("")
async def applications(
    service: UserService,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> tuple[ApplicationRecord, ...]:
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        rows = await repo.rows(
            "select payload from hiring.applications "
            "order by id offset :offset limit :limit",
            offset=offset,
            limit=limit,
        )
    return tuple(ApplicationRecord.model_validate(row["payload"]) for row in rows)


@router.post("/jobs/{job_id}", status_code=201)
async def save(job_id: UUID, service: UserService) -> ApplicationRecord:
    await require_job(service, job_id)
    async with service.db.unit_of_work() as work:
        job = await work.jobs.find(JobReference(job_id=job_id))
    if job is None:
        raise HTTPException(404)
    owner = service.owner_id
    identifier = uuid5(NAMESPACE_URL, f"application:{owner}:{job_id}")
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(owner)
        await repo.rows(
            "select pg_advisory_xact_lock(hashtextextended(:key,0))",
            key=str(identifier),
        )
        existing = await repo.rows(
            "select payload from hiring.applications where job_id=:job", job=job_id
        )
        if existing:
            return ApplicationRecord.model_validate(existing[0]["payload"])
        now = service.clock()
        record = ApplicationRecord(
            id=identifier,
            user_id=owner,
            job_id=job_id,
            created_at=now,
            updated_at=now,
        )
        async with AsyncSession(bind=repo.connection) as session:
            await Applications(session).create(record)
        return record


@router.get("/{application_id}")
async def application(application_id: UUID, service: UserService) -> ApplicationRecord:
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        record = await access.application(application_id)
    if record is None:
        raise HTTPException(404)
    return record


@router.post("/{application_id}/status")
async def change_status(
    application_id: UUID,
    change: StatusUpdate,
    service: UserService,
) -> ApplicationRecord:
    now = service.clock()
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        record = await access.application(application_id, lock=True)
        if record is None:
            raise HTTPException(404)
        if record.status != change.previous_status:
            raise HTTPException(409)
        if change.occurred_at and change.occurred_at > now:
            raise HTTPException(422)
        async with AsyncSession(bind=repo.connection) as session:
            await Applications(session).append_status_change(
                ApplicationStatusChange(
                    application_id=application_id,
                    actor_user_id=service.owner_id,
                    previous_status=record.status,
                    status=change.status,
                    changed_at=now,
                )
            )
        details = await access.details(application_id)
        if change.status.value == "applied_manually" and details.applied_at is None:
            await access.set_details(
                application_id,
                details.model_copy(update={"applied_at": change.occurred_at or now}),
            )
        updated = await access.application(application_id)
        if updated is None:
            raise HTTPException(404)
        return updated


@router.get("/{application_id}/timeline")
async def timeline(
    application_id: UUID,
    service: UserService,
) -> tuple[ApplicationStatusChange, ...]:
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        if await access.application(application_id) is None:
            raise HTTPException(404)
        return await access.events(application_id)


@router.get("/{application_id}/details")
async def details(application_id: UUID, service: UserService) -> ApplicationDetails:
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        if await access.application(application_id) is None:
            raise HTTPException(404)
        return await access.details(application_id)


@router.put("/{application_id}/details")
async def set_details(
    application_id: UUID,
    body: ApplicationDetails,
    service: UserService,
) -> ApplicationDetails:
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        if await access.application(application_id, lock=True) is None:
            raise HTTPException(404)
        if body.applied_at and body.applied_at > service.clock():
            raise HTTPException(422)
        await access.set_details(application_id, body)
    return body


@router.get("/{application_id}/follow-up")
async def readiness(application_id: UUID, service: UserService) -> FollowUp:
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        await access.scope(service.owner_id)
        record = await access.application(application_id)
        if record is None:
            raise HTTPException(404)
        return followup(record, await access.details(application_id), service.clock())


@router.post("/{application_id}/follow-up/{profile_id}", status_code=201)
async def create_followup(
    application_id: UUID,
    profile_id: UUID,
    service: UserService,
    idempotency_key: RequestKey,
) -> OutreachDraft:
    if not (
        service.settings.features.candidate_intelligence
        and service.settings.features.career_drafts
    ):
        raise HTTPException(404)
    owner = service.owner_id
    artifact_id = uuid5(
        NAMESPACE_URL,
        f"follow-up:{owner}:{application_id}:{profile_id}:{idempotency_key}",
    )
    async with service.db.workflow_transaction() as repo:
        access = ApplicationManagement(repo)
        career = CareerRecords(repo)
        await access.scope(owner)
        record = await access.application(application_id, lock=True)
        await career.scope(owner)
        if record is None or await career.profile(profile_id, lock=True) is None:
            raise HTTPException(404)
        existing = await career.artifact(artifact_id)
        if existing and isinstance(existing.result, OutreachDraft):
            return existing.result
        if service.settings.supabase.auth_enabled:
            job = await public_listing(repo, record.job_id)
        else:
            job = None
            public = await repo.rows(
                "select payload from hiring.jobs where id=:id", id=record.job_id
            )
            if public:
                job = JobPosting.model_validate(public[0]["payload"])
        if job is None:
            raise HTTPException(404)
        try:
            result = followup_draft(
                artifact_id,
                record,
                job.title,
                await access.details(application_id),
                service.clock(),
            )
        except ValueError:
            raise HTTPException(409) from None
        await career.store(
            owner,
            result.id,
            CareerArtifact(
                profile_id=profile_id,
                kind="draft",
                result=result,
            ),
        )
        return result
