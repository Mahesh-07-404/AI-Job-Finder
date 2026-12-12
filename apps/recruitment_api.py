"""Local operator recruitment graph, ranked routes and ownership endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from apps.hiring_api import _latest
from apps.research_api import OWNER, RequestKey, Service, _owned, _submit
from sdk.company.hiring_graph import HiringGraph, reachable
from sdk.company.route_ranking import RankedRoute
from sdk.contacts.ownership import ContactOwnership
from sdk.contacts.providers import capabilities
from sdk.core.context import ExecutionContext
from sdk.core.errors import ResourceNotFoundError
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.research.models import ResearchInput
from sdk.workflows.models import WorkflowProgress

router = APIRouter(prefix="/v1", tags=["recruitment-intelligence"])


class RouteView(DomainModel):
    route: RecruitmentRoute
    rank: RankedRoute


@router.post("/jobs/{job_id}/hiring-graph", status_code=202)
async def submit_graph(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="hiring_graph", subject_id=job_id),
        idempotency_key,
    )


@router.get("/jobs/{job_id}/hiring-graph")
async def job_graph(
    job_id: UUID,
    service: Service,
    depth: Annotated[int | None, Query(ge=0, le=5)] = None,
) -> HiringGraph:
    if not service.settings.features.hiring_graph:
        raise HTTPException(404)
    snapshot = await _latest(
        job_id, ("hiring_graph", "recruitment_intelligence"), service
    )
    if not snapshot.graph:
        raise HTTPException(404)
    if depth is None:
        return snapshot.graph
    nodes = reachable(
        snapshot.graph, min(depth, service.settings.research.hiring_graph_max_depth)
    )
    ids = {node.id for node in nodes}
    return HiringGraph(
        vacancy_id=job_id,
        nodes=nodes,
        edges=tuple(
            edge
            for edge in snapshot.graph.edges
            if edge.source in ids and edge.target in ids
        ),
    )


@router.post("/jobs/{job_id}/recruitment/rank", status_code=202)
async def submit_rank(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="recruitment_rank", subject_id=job_id),
        idempotency_key,
    )


@router.get("/jobs/{job_id}/recruitment/routes")
async def routes(job_id: UUID, service: Service) -> tuple[RouteView, ...]:
    if not service.settings.features.recruitment_ranking:
        raise HTTPException(404)
    try:
        report, _ = await service.recruitment.run(
            ResearchInput(objective="recruitment_rank", subject_id=job_id),
            ExecutionContext(user_id=OWNER, started_at=service.clock()),
        )
    except ResourceNotFoundError:
        raise HTTPException(404) from None
    if not report.ranking:
        return ()
    results = []
    async with service.db.unit_of_work() as work:
        for item in report.ranking.routes:
            route = await work.routes.get(item.route_id)
            if route:
                results.append(RouteView(route=route, rank=item))
    return tuple(results)


@router.post("/jobs/{job_id}/recruitment/discover", status_code=202)
async def submit_discovery(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="recruitment_discover", subject_id=job_id),
        idempotency_key,
    )


@router.post("/jobs/{job_id}/recruitment/intelligence", status_code=202)
async def submit_intelligence(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="recruitment_intelligence", subject_id=job_id),
        idempotency_key,
    )


@router.get("/recruitment/runs/{run_id}")
async def progress(run_id: UUID, service: Service) -> WorkflowProgress:
    run = await _owned(service, run_id)
    if not isinstance(run.input, ResearchInput) or run.input.objective not in {
        "hiring_graph",
        "recruitment_discover",
        "recruitment_rank",
        "contact_ownership",
        "recruitment_intelligence",
    }:
        raise HTTPException(404)
    return await service.get_progress(OWNER, run_id)


@router.post("/recruitment/routes/{route_id}/ownership", status_code=202)
async def submit_ownership(
    route_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="contact_ownership", subject_id=route_id),
        idempotency_key,
    )


@router.get("/recruitment/routes/{route_id}/ownership")
async def route_ownership(route_id: UUID, service: Service) -> ContactOwnership:
    if not service.settings.features.contact_ownership:
        raise HTTPException(404)
    try:
        return await service.recruitment.assess(route_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None


@router.get("/recruitment/routes/{route_id}/evidence")
async def route_evidence(
    route_id: UUID, service: Service
) -> tuple[EvidenceRecord, ...]:
    result = await route_ownership(route_id, service)
    refs = tuple(
        dict.fromkeys(
            result.assessment.ownership.evidence
            + result.assessment.ownership.contradictions
        )
    )
    async with service.db.unit_of_work() as work:
        records = [await work.evidence.get(ref.record_id) for ref in refs[:20]]
    return tuple(record for record in records if record is not None)


@router.get("/providers/contacts/capabilities")
def contact_capabilities() -> dict[str, str]:
    return capabilities()
