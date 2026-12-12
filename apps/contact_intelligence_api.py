"""Local operator contact reports and synthetic diagnostics."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from apps.research_api import OWNER, RequestKey, Service, _owned, _submit
from providers.research.model_gateway import local_model_enabled
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.reports import HiringIntelligenceReport
from sdk.core.models.verification import VerificationResult
from sdk.research.diagnostic import FIXTURE
from sdk.research.models import Objective, ResearchInput, ResearchReport
from sdk.workflows.models import WorkflowProgress

router = APIRouter(prefix="/v1", tags=["contact-reporting", "diagnostics"])


async def snapshot(
    run_id: UUID, service: Service, objective: Objective
) -> ResearchReport:
    run = await _owned(service, run_id)
    if not isinstance(run.input, ResearchInput) or run.input.objective != objective:
        raise HTTPException(404)
    for task in run.tasks:
        if task.result and task.result.research:
            return task.result.research
    raise HTTPException(409, detail=run.state.value)


@router.post("/recruitment/routes/{route_id}/validate", status_code=202)
async def validate(
    route_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="technical_validation", subject_id=route_id),
        idempotency_key,
    )


@router.get("/recruitment/routes/{route_id}/verification")
async def verification(
    route_id: UUID, service: Service
) -> tuple[VerificationResult, ...]:
    if not service.settings.features.email_validation:
        raise HTTPException(404)
    async with service.db.unit_of_work() as work:
        if not await work.routes.get(route_id):
            raise HTTPException(404)
        return await work.verification.list_for_route(route_id)


@router.post("/jobs/{job_id}/contact-intelligence", status_code=202)
async def submit_report(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="contact_report", subject_id=job_id),
        idempotency_key,
    )


async def progress(
    run_id: UUID, service: Service, objective: Objective
) -> WorkflowProgress:
    run = await _owned(service, run_id)
    if not isinstance(run.input, ResearchInput) or run.input.objective != objective:
        raise HTTPException(404)
    return await service.get_progress(OWNER, run_id)


@router.get("/contact-intelligence/{run_id}")
async def report_progress(run_id: UUID, service: Service) -> WorkflowProgress:
    return await progress(run_id, service, "contact_report")


@router.get("/reports/{report_id}")
async def report(report_id: UUID, service: Service) -> HiringIntelligenceReport:
    run = await _owned(service, report_id)
    if not isinstance(run.input, ResearchInput) or run.input.objective not in (
        "agent_research",
        "contact_report",
    ):
        raise HTTPException(404)
    result = await snapshot(report_id, service, run.input.objective)
    if result.contact_report is None:
        raise HTTPException(404)
    return result.contact_report


@router.get("/reports/{report_id}/evidence")
async def evidence(report_id: UUID, service: Service) -> tuple[EvidenceRecord, ...]:
    item = await report(report_id, service)
    async with service.db.unit_of_work() as work:
        records = [await work.evidence.get(ref.record_id) for ref in item.evidence]
    return tuple(
        record
        for record in records
        if record is not None and record.reference() in item.evidence
    )


@router.get("/reports/{report_id}/export", response_model=None)
async def export(
    report_id: UUID, service: Service, format: str = "json"
) -> HiringIntelligenceReport | PlainTextResponse:
    item = await report(report_id, service)
    if format == "json":
        return item
    if format != "markdown":
        raise HTTPException(422)
    lines = ["# Contact intelligence", "", f"Status {item.status.value}", ""]
    for route in item.recruitment_routes:
        lines.append(f"- {route.route_type.value} {route.url or route.email}")
    lines.extend(f"- Evidence {ref.record_id}" for ref in item.evidence)
    lines.extend(f"- {limit.description}" for limit in item.limitations)
    return PlainTextResponse("\n".join(lines) + "\n")


@router.get("/providers/verification/capabilities")
def verification_capabilities(service: Service) -> dict[str, bool]:
    settings = service.settings
    enabled = settings.features.email_validation and settings.features.contact_ownership
    dns = enabled and settings.security.allow_external_providers
    return {
        "dns": dns,
        "zerobounce": dns
        and settings.verification.enabled
        and settings.verification.provider == "zerobounce",
    }


@router.get("/providers/ai/capabilities")
def ai_capabilities(service: Service) -> dict[str, bool]:
    enabled = service.settings.features.agent_diagnostic
    return {
        "synthetic_mock": enabled,
        "structured_output": enabled,
        "local_ollama": enabled and local_model_enabled(service.settings.ai),
        "streaming": False,
        "external_generation": False,
    }


@router.post("/agents/diagnostic", status_code=202)
async def submit_diagnostic(
    service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="agent_diagnostic", subject_id=FIXTURE),
        idempotency_key,
    )


@router.get("/agents/runs/{run_id}")
async def diagnostic_result(run_id: UUID, service: Service) -> ResearchReport:
    return await snapshot(run_id, service, "agent_diagnostic")


@router.get("/agents/runs/{run_id}/progress")
async def diagnostic_progress(run_id: UUID, service: Service) -> WorkflowProgress:
    return await progress(run_id, service, "agent_diagnostic")


@router.post("/agents/runs/{run_id}/cancel")
async def cancel(run_id: UUID, service: Service) -> dict[str, str]:
    await diagnostic_progress(run_id, service)
    item = await service.cancel(OWNER, run_id)
    return {"state": item.state.value}
