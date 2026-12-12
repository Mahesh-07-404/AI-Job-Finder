"""Local operator career preferences, private results and in-app alerts."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from apps.auth import UserService, require_job
from apps.research_api import RequestKey, _owned, _submit
from database.career import Alert, CareerRecords
from sdk.career import CandidateRecord, CareerArtifact, CareerDraftType
from sdk.research.models import Objective, ResearchInput
from sdk.workflows.models import WorkflowProgress

router = APIRouter(prefix="/v1/career", tags=["career"])


@router.put("/profiles/{profile_id}")
async def save_profile(
    profile_id: UUID,
    record: CandidateRecord,
    service: UserService,
) -> CandidateRecord:
    if not service.settings.features.candidate_intelligence:
        raise HTTPException(404)
    if profile_id != record.profile.id:
        raise HTTPException(422)
    if len(record.model_dump_json().encode()) > 24_000:
        raise HTTPException(413)
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        if not await career.update(service.owner_id, record):
            raise HTTPException(404)
    return record


@router.get("/profiles/{profile_id}")
async def profile(profile_id: UUID, service: UserService) -> CandidateRecord:
    if not service.settings.features.candidate_intelligence:
        raise HTTPException(404)
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        record = await career.profile(profile_id)
    if record is None:
        raise HTTPException(404)
    return record


@router.delete("/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: UUID, service: UserService) -> Response:
    if not service.settings.features.candidate_intelligence:
        raise HTTPException(404)
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        if not await career.remove(profile_id):
            raise HTTPException(404)
    return Response(status_code=204)


async def enqueue(
    objective: Objective,
    subject: UUID,
    profile_id: UUID,
    service: UserService,
    key: str,
    draft_type: CareerDraftType | None = None,
) -> dict[str, UUID]:
    await profile(profile_id, service)
    if objective in {"career_match", "career_draft"}:
        await require_job(service, subject)
    return await _submit(
        service,
        ResearchInput(
            objective=objective,
            subject_id=subject,
            candidate_id=profile_id,
            draft_type=draft_type,
        ),
        key,
    )


@router.post("/profiles/{profile_id}/discovery/{source_id}", status_code=202)
async def discover(
    profile_id: UUID,
    source_id: UUID,
    service: UserService,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await enqueue(
        "discover_jobs", source_id, profile_id, service, idempotency_key
    )


@router.post("/profiles/{profile_id}/resume/{document_id}", status_code=202)
async def resume(
    profile_id: UUID,
    document_id: UUID,
    service: UserService,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await enqueue(
        "resume_review", document_id, profile_id, service, idempotency_key
    )


@router.post("/profiles/{profile_id}/matches/{job_id}", status_code=202)
async def match(
    profile_id: UUID,
    job_id: UUID,
    service: UserService,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await enqueue("career_match", job_id, profile_id, service, idempotency_key)


@router.post("/profiles/{profile_id}/drafts/{job_id}", status_code=202)
async def draft(
    profile_id: UUID,
    job_id: UUID,
    service: UserService,
    idempotency_key: RequestKey,
    draft_type: CareerDraftType | None = None,
) -> dict[str, UUID]:
    return await enqueue(
        "career_draft", job_id, profile_id, service, idempotency_key, draft_type
    )


@router.get("/artifacts/{run_id}")
async def artifact(run_id: UUID, service: UserService) -> CareerArtifact:
    if not service.settings.features.candidate_intelligence:
        raise HTTPException(404)
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        record = await career.artifact(run_id)
    if record is None:
        raise HTTPException(404)
    return record


@router.get("/profiles/{profile_id}/notifications")
async def notices(profile_id: UUID, service: UserService) -> tuple[Alert, ...]:
    if not service.settings.features.in_app_monitoring:
        raise HTTPException(404)
    await profile(profile_id, service)
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        return await career.alerts(profile_id)


@router.post("/profiles/{profile_id}/notifications/{job_id}/read", status_code=204)
async def read_notice(profile_id: UUID, job_id: UUID, service: UserService) -> Response:
    if not service.settings.features.in_app_monitoring:
        raise HTTPException(404)
    await profile(profile_id, service)
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        if not await career.read_alert(profile_id, job_id, service.clock()):
            raise HTTPException(404)
    return Response(status_code=204)


@router.get("/runs/{run_id}")
async def run_status(run_id: UUID, service: UserService) -> WorkflowProgress:
    run = await _owned(service, run_id)
    if not isinstance(run.input, ResearchInput) or run.input.objective not in {
        "discover_jobs",
        "career_match",
        "career_draft",
        "resume_review",
    }:
        raise HTTPException(404)
    return await service.get_progress(service.owner_id, run_id)
