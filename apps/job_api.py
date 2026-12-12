"""Token-gated submission, progress and persisted job knowledge."""

from hmac import compare_digest
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from apps.config import Settings
from apps.workflow_service import WorkflowConflict, WorkflowService
from sdk.core.errors import RepositoryError, ResourceNotFoundError
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.jobs import JobPosting, JobReference
from sdk.jobs.report import AnalysisInput, JobIntelligenceReport
from sdk.jobs.resolver import PLATFORMS
from sdk.workflows.models import Key, WorkflowProgress, WorkflowRun

OWNER = UUID("cf110b02-a4a9-4eb1-abf2-4f7177e0e2ee")
router = APIRouter(prefix="/v1", tags=["job-intelligence"])


def job_service(
    request: Request, authorization: Annotated[str | None, Header()] = None
) -> WorkflowService:
    settings: Settings = request.app.state.settings
    token = settings.workflow.workflow_admin_token.get_secret_value()
    if not (
        not settings.supabase.auth_enabled
        and settings.features.job_analysis
        and settings.workflow.worker_enabled
        and settings.app_env in {"development", "testing"}
        and len(token) >= 32
    ):
        raise HTTPException(404)
    if not compare_digest((authorization or "").encode(), f"Bearer {token}".encode()):
        raise HTTPException(401)
    return WorkflowService(request.app.state.database, settings)


Service = Annotated[WorkflowService, Depends(job_service)]
Offset = Annotated[int, Query(ge=0, le=10_000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def capabilities() -> tuple[dict[str, Any], ...]:
    return tuple(
        {
            "platform": item.name,
            "domains": item.domains,
            "access": item.access,
            "recognition_implemented": True,
            "retrieval_implemented": item.access == "public_api"
            or item.name == "official_careers",
            "authorized_credentials_required": item.authorized_credentials_required,
            "requires_operator_allowlist": item.name == "official_careers",
            "validation": "synthetic_fixtures"
            if item.access == "public_api"
            else "policy_only",
        }
        for item in PLATFORMS
    )


@router.get("/job-sources/capabilities")
def sources() -> tuple[dict[str, Any], ...]:
    return capabilities()


@router.post("/jobs/analyze", status_code=202)
async def analyze(
    payload: AnalysisInput, service: Service, idempotency_key: Annotated[Key, Header()]
) -> dict[str, UUID]:
    try:
        run = await service.submit(OWNER, payload, idempotency_key)
    except WorkflowConflict:
        raise HTTPException(409) from None
    except RepositoryError:
        raise HTTPException(503) from None
    return {"run_id": run.id}


async def _run(service: Service, run_id: UUID) -> WorkflowRun:
    try:
        return await service.get_status(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None
    except RepositoryError:
        raise HTTPException(503) from None


@router.get("/jobs/analysis/{run_id}")
async def progress(run_id: UUID, service: Service) -> WorkflowProgress:
    try:
        return await service.get_progress(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None
    except RepositoryError:
        raise HTTPException(503) from None


@router.get("/jobs/analysis/{run_id}/result")
async def result(run_id: UUID, service: Service) -> JobIntelligenceReport:
    run = await _run(service, run_id)
    for task in run.tasks:
        if task.result and task.result.analysis:
            return task.result.analysis
    raise HTTPException(409)


@router.post("/jobs/analysis/{run_id}/cancel")
async def cancel(run_id: UUID, service: Service) -> dict[str, str]:
    try:
        run = await service.cancel(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None
    except RepositoryError:
        raise HTTPException(503) from None
    return {"state": run.state.value}


@router.get("/jobs")
async def jobs(
    service: Service, offset: Offset = 0, limit: Limit = 25
) -> tuple[JobPosting, ...]:
    async with service.db.unit_of_work() as work:
        return await work.jobs.page(offset, limit)


@router.get("/jobs/{job_id}")
async def job(job_id: UUID, service: Service) -> JobPosting:
    async with service.db.unit_of_work() as work:
        found = await work.jobs.find(JobReference(job_id=job_id))
    if found is None:
        raise HTTPException(404)
    return found


@router.get("/companies")
async def companies(
    service: Service, offset: Offset = 0, limit: Limit = 25
) -> tuple[CompanyIdentity, ...]:
    async with service.db.unit_of_work() as work:
        return await work.companies.page(offset, limit)


@router.get("/companies/{company_id}")
async def company(company_id: UUID, service: Service) -> CompanyIdentity:
    async with service.db.unit_of_work() as work:
        found = await work.companies.get(company_id)
    if found is None:
        raise HTTPException(404)
    return found
