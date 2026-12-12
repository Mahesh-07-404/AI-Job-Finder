"""Local, token-gated entity, knowledge and recruitment intelligence routes."""

from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, HTTPException
from pydantic import Field

from apps.research_api import OWNER, RequestKey, Service, _owned, _submit
from sdk.company.entity_resolution import MergeReview, review
from sdk.core.errors import HiringIntelligenceError, ResourceNotFoundError
from sdk.core.models.base import DomainModel
from sdk.research.knowledge import Chunk
from sdk.research.models import Objective, ResearchInput, ResearchReport
from sdk.workflows.models import WorkflowProgress, WorkflowRun

router = APIRouter(prefix="/v1", tags=["hiring-intelligence"])


class EntityRequest(DomainModel):
    kind: Literal["company", "job"]
    subject_id: UUID
    candidate_id: UUID | None = None


class IndexRequest(DomainModel):
    document_id: UUID
    force: bool = False


class KnowledgeRequest(DomainModel):
    query: Annotated[str, Field(min_length=1, max_length=500)]
    mode: Literal["lexical", "semantic", "hybrid"] = "hybrid"


class ReviewRequest(DomainModel):
    run_id: UUID
    candidate_id: UUID
    action: Literal["confirm", "reject", "reverse"]
    reason: Annotated[str, Field(min_length=1, max_length=300)]
    previous_id: UUID | None = None


async def _latest(
    subject: UUID, objectives: tuple[str, ...], service: Service
) -> ResearchReport:
    async with service.db.workflow_transaction() as repo:
        rows = await repo.rows(
            "select payload from hiring.workflow_runs where owner_id=:owner "
            "and definition='bounded_research' and state in ('completed','partial') "
            "and payload->'input'->>'objective'=any(:objectives) "
            "and payload->'input'->>'subject_id'=:subject "
            "order by created_at desc limit 1",
            owner=OWNER,
            objectives=list(objectives),
            subject=str(subject),
        )
    if rows:
        run = WorkflowRun.model_validate(rows[0]["payload"])
        for task in run.tasks:
            if task.result and task.result.research:
                return task.result.research
    raise HTTPException(404)


@router.post("/entities/resolve", status_code=202)
async def resolve_entity(
    data: EntityRequest, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    payload = ResearchInput(
        objective="resolve_company" if data.kind == "company" else "resolve_job",
        subject_id=data.subject_id,
        candidate_id=data.candidate_id,
    )
    return await _submit(service, payload, idempotency_key)


@router.get("/entities/{entity_id}/resolution")
async def entity_resolution(entity_id: UUID, service: Service) -> ResearchReport:
    if not service.settings.features.entity_resolution:
        raise HTTPException(404)
    result = await _latest(entity_id, ("resolve_company", "resolve_job"), service)
    async with service.db.workflow_transaction() as repo:
        await repo.rows(
            "select set_config('hiring.review_owner', :owner, true)", owner=str(OWNER)
        )
        rows = await repo.rows(
            "select candidate_id from hiring.entity_merge_reviews e "
            "where owner_id=:owner and subject_id=:subject "
            "and payload->>'action'='confirm' "
            "and not exists (select 1 from hiring.entity_merge_reviews r "
            "where r.reverses=e.id) "
            "order by created_at desc limit 1",
            owner=OWNER,
            subject=entity_id,
        )
    return result.model_copy(
        update={"canonical_entity_id": rows[0]["candidate_id"] if rows else None}
    )


@router.post("/entities/reviews")
async def record_review(
    data: ReviewRequest, service: Service, idempotency_key: RequestKey
) -> MergeReview:
    if not service.settings.features.entity_resolution:
        raise HTTPException(404)
    run = await _owned(service, data.run_id)
    match = next(
        (
            item
            for task in run.tasks
            if task.result and task.result.research
            for item in task.result.research.matches
            if item.candidate_id == data.candidate_id
        ),
        None,
    )
    if not match:
        raise HTTPException(404)
    identifier = uuid5(NAMESPACE_URL, f"hiring-review:{OWNER}:{idempotency_key}")
    if data.action == "confirm":
        objective: Objective = (
            "resolve_company" if match.kind == "company" else "resolve_job"
        )
        current = await service.hiring.run(
            ResearchInput(
                objective=objective,
                subject_id=match.subject_id,
                candidate_id=match.candidate_id,
            )
        )
        if match not in current.matches:
            raise HTTPException(409)
    async with service.db.workflow_transaction() as repo:
        await repo.rows(
            "select set_config('hiring.review_owner', :owner, true)", owner=str(OWNER)
        )
        await repo.rows(
            "select pg_advisory_xact_lock(hashtextextended(:key, 0))",
            key=f"hiring-review:{OWNER}",
        )
        existing = await repo.rows(
            "select payload from hiring.entity_merge_reviews "
            "where owner_id=:owner and id=:id",
            owner=OWNER,
            id=identifier,
        )
        if existing:
            saved = MergeReview.model_validate(existing[0]["payload"])
            if (saved.match, saved.action, saved.reason, saved.reverses) != (
                match,
                data.action,
                data.reason.strip(),
                data.previous_id,
            ):
                raise HTTPException(409)
            return saved
        previous = None
        if data.previous_id:
            rows = await repo.rows(
                "select payload from hiring.entity_merge_reviews "
                "where owner_id=:owner and id=:id",
                owner=OWNER,
                id=data.previous_id,
            )
            if not rows:
                raise HTTPException(404)
            previous = MergeReview.model_validate(rows[0]["payload"])
            if await repo.rows(
                "select id from hiring.entity_merge_reviews "
                "where owner_id=:owner and reverses=:id",
                owner=OWNER,
                id=previous.id,
            ):
                raise HTTPException(409)
        if bool(previous) != (data.action == "reverse"):
            raise HTTPException(422)
        if data.action == "confirm" and await repo.rows(
            "select e.id from hiring.entity_merge_reviews e "
            "where e.owner_id=:owner and e.payload->>'action'='confirm' "
            "and (e.subject_id in (:subject,:candidate) or e.candidate_id=:subject) "
            "and not exists (select 1 from hiring.entity_merge_reviews r "
            "where r.reverses=e.id) "
            "limit 1",
            owner=OWNER,
            subject=match.subject_id,
            candidate=match.candidate_id,
        ):
            raise HTTPException(409)
        try:
            event = review(match, data.action, data.reason, service.clock(), previous)
        except ValueError:
            raise HTTPException(422) from None
        event = event.model_copy(update={"id": identifier})
        await repo.rows(
            "insert into hiring.entity_merge_reviews"
            "(id,owner_id,subject_id,candidate_id,reverses,payload,created_at) "
            "values (:id,:owner,:subject,:candidate,:reverses,"
            "cast(:body as jsonb),:at)",
            id=event.id,
            owner=OWNER,
            subject=match.subject_id,
            candidate=match.candidate_id,
            reverses=event.reverses,
            body=event.model_dump_json(),
            at=event.reviewed_at,
        )
        return event


@router.post("/knowledge/index", status_code=202)
async def index_document(
    data: IndexRequest,
    service: Service,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(
            objective="index_document",
            subject_id=data.document_id,
            force_reindex=data.force,
        ),
        idempotency_key,
    )


@router.get("/knowledge/indexing/{run_id}")
async def indexing_status(run_id: UUID, service: Service) -> WorkflowProgress:
    run = await _owned(service, run_id)
    if (
        not isinstance(run.input, ResearchInput)
        or run.input.objective != "index_document"
    ):
        raise HTTPException(404)
    return await service.get_progress(OWNER, run_id)


@router.post("/knowledge/retrieve")
async def retrieve(data: KnowledgeRequest, service: Service) -> tuple[Chunk, ...]:
    try:
        return await service.hiring.retrieve(OWNER, data.query, data.mode)
    except ResourceNotFoundError:
        raise HTTPException(404) from None
    except HiringIntelligenceError:
        raise HTTPException(503) from None


@router.post("/companies/{company_id}/intelligence", status_code=202)
async def submit_company(
    company_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="company_intelligence", subject_id=company_id),
        idempotency_key,
    )


@router.get("/companies/{company_id}/intelligence")
async def read_company(company_id: UUID, service: Service) -> ResearchReport:
    if not service.settings.features.company_intelligence:
        raise HTTPException(404)
    return await _latest(company_id, ("company_intelligence",), service)


@router.post("/jobs/{job_id}/responsibility", status_code=202)
async def submit_responsibility(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="recruitment_responsibility", subject_id=job_id),
        idempotency_key,
    )


@router.get("/jobs/{job_id}/responsibility")
async def read_responsibility(job_id: UUID, service: Service) -> ResearchReport:
    if not service.settings.features.recruitment_responsibility:
        raise HTTPException(404)
    return await _latest(job_id, ("recruitment_responsibility",), service)


@router.post("/jobs/{job_id}/relevance", status_code=202)
async def submit_relevance(
    job_id: UUID, service: Service, idempotency_key: RequestKey
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="hiring_relevance", subject_id=job_id),
        idempotency_key,
    )


@router.get("/jobs/{job_id}/relevance")
async def read_relevance(job_id: UUID, service: Service) -> ResearchReport:
    if not service.settings.features.hiring_relevance:
        raise HTTPException(404)
    return await _latest(job_id, ("hiring_relevance",), service)


@router.post("/jobs/{job_id}/intelligence", status_code=202)
async def submit_hiring_intelligence(
    job_id: UUID,
    service: Service,
    idempotency_key: RequestKey,
) -> dict[str, UUID]:
    return await _submit(
        service,
        ResearchInput(objective="hiring_intelligence", subject_id=job_id),
        idempotency_key,
    )
