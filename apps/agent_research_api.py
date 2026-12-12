"""Operator entry points for supervised research and manual source sync."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from apps.contact_intelligence_api import progress, snapshot
from apps.research_api import OWNER, RequestKey, Service, _owned, _submit
from sdk.research.agent_plan import ResearchPlan
from sdk.research.models import ResearchInput, ResearchReport
from sdk.workflows.models import WorkflowProgress

router = APIRouter(prefix="/v1", tags=["supervised research", "sources"])


@router.post("/jobs/{job_id}/agent-research", status_code=202)
async def submit_research(
    job_id: UUID,
    service: Service,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="agent_research", subject_id=job_id),
        idempotency_key,
    )


@router.get("/agent-research/{run_id}")
async def research_progress(run_id: UUID, service: Service) -> WorkflowProgress:
    return await progress(run_id, service, "agent_research")


@router.get("/agent-research/{run_id}/plan")
async def research_plan(run_id: UUID, service: Service) -> ResearchPlan:
    run = await _owned(service, run_id)
    if (
        not isinstance(run.input, ResearchInput)
        or run.input.objective != "agent_research"
    ):
        raise HTTPException(404)
    for task in run.tasks:
        if task.result and task.result.agent_plan:
            return task.result.agent_plan
    raise HTTPException(409)


@router.get("/agent-research/{run_id}/result")
async def research_result(run_id: UUID, service: Service) -> ResearchReport:
    return await snapshot(run_id, service, "agent_research")


@router.post("/agent-research/{run_id}/cancel")
async def research_cancel(run_id: UUID, service: Service) -> dict[str, str]:
    await research_progress(run_id, service)
    return {"state": (await service.cancel(OWNER, run_id)).state.value}


@router.get("/job-sources")
def sources(service: Service) -> dict[UUID, str]:
    return service.source_boards()


@router.post("/job-sources/{source_id}/sync", status_code=202)
async def sync(
    source_id: UUID,
    service: Service,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="source_sync", subject_id=source_id),
        idempotency_key,
    )


@router.get("/job-sources/runs/{run_id}")
async def sync_progress(run_id: UUID, service: Service) -> WorkflowProgress:
    return await progress(run_id, service, "source_sync")


@router.get("/job-sources/runs/{run_id}/result")
async def sync_result(run_id: UUID, service: Service) -> ResearchReport:
    return await snapshot(run_id, service, "source_sync")
