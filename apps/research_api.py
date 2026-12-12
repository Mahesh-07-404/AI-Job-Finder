"""Local operator endpoints for internal-record research and private documents."""

import re
from hashlib import sha256
from hmac import compare_digest
from typing import Annotated
from uuid import NAMESPACE_URL, UUID, uuid5

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from apps.auth import UserService
from apps.config import Settings
from apps.workflow_service import WorkflowConflict, WorkflowService
from sdk.career import LOCAL_OWNER
from sdk.core import ExecutionContext
from sdk.core.errors import HiringIntelligenceError, ResourceNotFoundError
from sdk.core.interfaces import DocumentUpload
from sdk.core.models.evidence import EvidenceRecord
from sdk.evidence.assessment import DEFERRED, ClaimAssessment, assess
from sdk.jobs.classification import RoleClassificationResult
from sdk.research.models import ResearchInput, ResearchReport
from sdk.storage.adapters.supabase import SupabaseStorage
from sdk.storage.models import DocumentAsset
from sdk.storage.processing import MEDIA
from sdk.workflows.models import Key, WorkflowProgress, WorkflowRun

OWNER = LOCAL_OWNER
router = APIRouter(prefix="/v1", tags=["research"])


def service_for(
    request: Request, authorization: Annotated[str | None, Header()] = None
) -> WorkflowService:
    settings: Settings = request.app.state.settings
    token = settings.workflow.workflow_admin_token.get_secret_value()
    if not (
        not settings.supabase.auth_enabled
        and settings.workflow.worker_enabled
        and settings.app_env in {"development", "testing"}
        and len(token) >= 32
    ):
        raise HTTPException(404)
    if not compare_digest((authorization or "").encode(), f"Bearer {token}".encode()):
        raise HTTPException(401)
    return WorkflowService(request.app.state.database, settings, owner_id=OWNER)


Service = Annotated[WorkflowService, Depends(service_for)]
RequestKey = Annotated[Key, Header()]


async def _submit(
    service: WorkflowService, payload: ResearchInput, key: str
) -> dict[str, UUID]:
    if not service.allows_research(payload):
        raise HTTPException(404)
    try:
        run = await service.submit(service.owner_id, payload, key)
    except WorkflowConflict:
        raise HTTPException(409) from None
    except HiringIntelligenceError:
        raise HTTPException(503) from None
    return {"run_id": run.id}


@router.post("/research/runs", status_code=202)
async def submit(
    data: ResearchInput, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(service, data, idempotency_key)


@router.post("/jobs/{job_id}/classify", status_code=202)
async def classification(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="classify_job", subject_id=job_id),
        idempotency_key,
    )


async def _owned(service: WorkflowService, run_id: UUID) -> WorkflowRun:
    try:
        return await service.get_status(service.owner_id, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None


@router.get("/research/runs/{run_id}")
async def status(run_id: UUID, service: Service) -> WorkflowProgress:
    try:
        return await service.get_progress(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None


@router.get("/research/runs/{run_id}/result")
async def result(run_id: UUID, service: Service) -> ResearchReport:
    run = await _owned(service, run_id)
    for task in run.tasks:
        if task.result and task.result.research:
            return task.result.research
    raise HTTPException(409)


@router.post("/research/runs/{run_id}/cancel")
async def cancel(run_id: UUID, service: Service) -> dict[str, str]:
    try:
        run = await service.cancel(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None
    return {"state": run.state.value}


@router.get("/jobs/{job_id}/classification")
async def latest_classification(
    job_id: UUID, service: Service
) -> RoleClassificationResult:
    if not service.settings.features.role_classification:
        raise HTTPException(404)
    async with service.db.workflow_transaction() as repo:
        rows = await repo.rows(
            "select payload from hiring.workflow_runs where owner_id=:owner "
            "and definition='bounded_research' and state in ('completed','partial') "
            "and payload->'input'->>'objective'='classify_job' "
            "and payload->'input'->>'subject_id'=:id order by created_at desc limit 1",
            owner=OWNER,
            id=str(job_id),
        )
    if rows:
        run = WorkflowRun.model_validate(rows[0]["payload"])
        for task in run.tasks:
            outcome = task.result.research if task.result else None
            if outcome and outcome.classification:
                return outcome.classification
    raise HTTPException(404)


@router.get("/providers/search/capabilities")
def search_capabilities() -> dict[str, str]:
    return {"brave": "fixture-tested", "tavily": "fixture-tested", "exa": "evaluated"}


@router.get("/evidence/claims/{claim_id}")
async def claim_records(
    claim_id: UUID,
    service: Service,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> tuple[EvidenceRecord, ...]:
    if not service.settings.features.evidence_assessment:
        raise HTTPException(404)
    async with service.db.unit_of_work() as work:
        rows = await work.evidence.list_for_claim(claim_id, limit=limit, offset=offset)
    if not rows or rows[0].claim.category in DEFERRED:
        raise HTTPException(404)
    return rows


@router.get("/evidence/claims/{claim_id}/assessment")
async def current_assessment(claim_id: UUID, service: Service) -> ClaimAssessment:
    rows = await claim_records(claim_id, service)
    return assess(rows[0].claim, rows, service.clock())


@router.get("/evidence/{evidence_id}")
async def observation(evidence_id: UUID, service: Service) -> EvidenceRecord:
    if not service.settings.features.evidence_assessment:
        raise HTTPException(404)
    async with service.db.unit_of_work() as work:
        record = await work.evidence.get(evidence_id)
    if not record or record.claim.category in DEFERRED:
        raise HTTPException(404)
    return record


@router.post("/documents", status_code=202)
async def upload_document(
    request: Request, service: UserService, idempotency_key: RequestKey
) -> dict[str, UUID]:
    storage = service.settings.storage
    if not (storage.enabled and service.settings.features.document_processing):
        raise HTTPException(404)
    filename = request.headers.get("x-document-filename")
    if filename is not None and not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_. -]{0,159}", filename
    ):
        raise HTTPException(422)
    submitted_type = request.headers.get("content-type", "").split(";")[0].lower()
    if submitted_type not in {MEDIA[fmt] for fmt in storage.allowed_file_types}:
        raise HTTPException(415)
    maximum = min(
        storage.max_file_size_mb * 1024 * 1024,
        service.settings.security.max_request_bytes,
    )
    buffer = bytearray()
    async for chunk in request.stream():
        if len(buffer) + len(chunk) > maximum:
            raise HTTPException(413)
        buffer.extend(chunk)
    if not buffer:
        raise HTTPException(422)
    document_id = uuid5(
        NAMESPACE_URL, f"hiring-document:{service.owner_id}:{idempotency_key}"
    )
    context = ExecutionContext(user_id=service.owner_id, started_at=service.clock())
    async with service.db.unit_of_work() as work:
        existing = await work.documents.get(document_id, service.owner_id)
    if existing and (
        existing.content_hash != sha256(buffer).hexdigest()
        or existing.media_type != submitted_type
    ):
        raise HTTPException(409)
    if not existing:
        try:
            async with httpx.AsyncClient(trust_env=False) as client:
                asset = await SupabaseStorage(service.settings, client).store_asset(
                    DocumentUpload(
                        document_id=document_id,
                        media_type=submitted_type,
                        content=bytes(buffer),
                    ),
                    context,
                )
            asset = asset.model_copy(update={"original_filename": filename})
            async with service.db.unit_of_work() as work:
                await work.documents.create(asset)
                await work.commit()
        except HiringIntelligenceError:
            raise HTTPException(422) from None
    answer = await _submit(
        service,
        ResearchInput(objective="process_document", subject_id=document_id),
        f"doc-{document_id.hex}",
    )
    return answer | {"document_id": document_id}


@router.get("/documents/{document_id}")
async def document(document_id: UUID, service: UserService) -> DocumentAsset:
    if not service.settings.features.document_processing:
        raise HTTPException(404)
    async with service.db.unit_of_work() as work:
        asset = await work.documents.get(document_id, service.owner_id)
    if not asset:
        raise HTTPException(404)
    return asset


@router.get("/documents/{document_id}/status")
async def document_status(document_id: UUID, service: UserService) -> WorkflowProgress:
    await document(document_id, service)
    async with service.db.workflow_transaction() as repo:
        rows = await repo.rows(
            "select id from hiring.workflow_runs where owner_id=:owner "
            "and definition='bounded_research' "
            "and payload->'input'->>'objective'='process_document' "
            "and payload->'input'->>'subject_id'=:id order by created_at desc limit 1",
            owner=service.owner_id,
            id=str(document_id),
        )
    if not rows:
        raise HTTPException(404)
    return await status(rows[0]["id"], service)
