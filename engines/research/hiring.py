"""Evidence-backed hiring objectives with no independent contact discovery."""

from datetime import UTC, datetime
from uuid import UUID

from apps.config import Settings
from database.connection import Database
from database.knowledge import retrieve_chunks
from database.unit_of_work import UnitOfWork
from providers.research.embeddings import OllamaEmbeddings
from sdk.company.entity_resolution import companies, jobs
from sdk.company.intelligence import CompanyProfile, profile
from sdk.company.relevance import Relevance, relevance
from sdk.company.responsibility import assess_responsibility
from sdk.core.errors import ProviderUnavailableError, ResourceNotFoundError
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import EvidenceRecord, EvidenceReference
from sdk.core.models.jobs import JobReference
from sdk.jobs.classification import classify
from sdk.research.knowledge import Chunk, Embeddings, LocalHashEmbedding, assemble
from sdk.research.models import ResearchInput, ResearchReport

OBJECTIVES = frozenset(
    {
        "resolve_company",
        "resolve_job",
        "index_document",
        "company_intelligence",
        "recruitment_responsibility",
        "hiring_relevance",
        "hiring_intelligence",
    }
)


async def observations(
    work: UnitOfWork, refs: tuple[EvidenceReference, ...]
) -> tuple[EvidenceRecord, ...]:
    records = []
    for ref in tuple(dict.fromkeys(refs))[:100]:
        record = await work.evidence.get(ref.record_id)
        if record and record.reference() == ref:
            records.append(record)
    return tuple(records)


async def company_profile(
    work: UnitOfWork, company: CompanyIdentity, now: datetime
) -> CompanyProfile:
    refs = (
        *company.evidence,
        *(ref for domain in company.domains for ref in domain.evidence),
        *(ref for link in company.relationships for ref in link.evidence),
        *(ref for dep in company.departments for ref in dep.evidence),
    )
    return profile(
        company,
        (
            *await observations(work, refs),
            *await work.evidence.list_for_subject(company.id),
        ),
        now,
    )


class HiringService:
    def __init__(self, db: Database, settings: Settings) -> None:
        self.db, self.settings = db, settings

    def embedder(self) -> Embeddings:
        opts = self.settings.research
        if opts.embedding_provider == "ollama":
            return OllamaEmbeddings(
                opts.embedding_model, opts.embedding_timeout_seconds
            )
        return LocalHashEmbedding()

    def allowed(self, request: ResearchInput) -> bool:
        flags = self.settings.features
        return {
            "resolve_company": flags.entity_resolution,
            "resolve_job": flags.entity_resolution,
            "index_document": flags.knowledge_retrieval
            and self.settings.storage.enabled,
            "company_intelligence": flags.company_intelligence,
            "recruitment_responsibility": flags.recruitment_responsibility,
            "hiring_relevance": flags.hiring_relevance,
            "hiring_intelligence": flags.hiring_relevance
            and flags.recruitment_responsibility
            and flags.entity_resolution
            and flags.company_intelligence,
        }.get(request.objective, False)

    async def retrieve(self, owner: UUID, query: str, mode: str) -> tuple[Chunk, ...]:
        opts = self.settings.research
        if (
            not self.settings.features.knowledge_retrieval
            or not query.strip()
            or len(query) > 500
        ):
            raise ResourceNotFoundError()
        provider = self.embedder()
        try:
            vector = (
                (await provider.embed((query,)))[0]
                if mode in {"semantic", "hybrid"}
                else None
            )
        except ProviderUnavailableError:
            if mode == "semantic":
                raise
            vector = None
        limit = min(60, opts.retrieval_top_k * 3)
        async with self.db.workflow_transaction() as repo:
            lexical = (
                await retrieve_chunks(
                    repo,
                    owner,
                    provider.model,
                    query,
                    None,
                    limit,
                    self.settings.security.data_retention_days,
                )
                if mode != "semantic"
                else ()
            )
            semantic = (
                await retrieve_chunks(
                    repo,
                    owner,
                    provider.model,
                    query,
                    vector,
                    limit,
                    self.settings.security.data_retention_days,
                )
                if vector is not None
                else ()
            )
        return assemble(
            lexical,
            semantic,
            top_k=opts.retrieval_top_k,
            max_tokens=opts.retrieval_max_context_tokens,
        )

    async def run(self, request: ResearchInput) -> ResearchReport:
        now = datetime.now(UTC)
        async with self.db.unit_of_work() as work:
            if request.objective in {"company_intelligence", "resolve_company"}:
                company = await work.companies.get(request.subject_id)
                if not company:
                    raise ResourceNotFoundError()
                if request.objective == "company_intelligence":
                    result = await company_profile(work, company, now)
                    return ResearchReport(
                        objective=request.objective,
                        subject_id=request.subject_id,
                        status="complete" if not result.information_gaps else "partial",
                        company_profile=result,
                        limitations=result.information_gaps,
                    )
                candidates: dict[UUID, CompanyIdentity] = {}
                if request.candidate_id and request.candidate_id != company.id:
                    candidate = await work.companies.get(request.candidate_id)
                    if candidate:
                        candidates[candidate.id] = candidate
                elif not request.candidate_id:
                    if company.official_name:
                        for candidate in await work.companies.name_candidates(
                            company.official_name, limit=10
                        ):
                            candidates[candidate.id] = candidate
                    for domain in company.domains[:3]:
                        for candidate in await work.companies.find_by_domain(
                            domain.hostname, limit=10
                        ):
                            candidates[candidate.id] = candidate
                candidates.pop(company.id, None)
                matches = []
                for candidate in tuple(candidates.values())[:10]:
                    refs = tuple(
                        ref
                        for item in (company, candidate)
                        for domain in item.domains
                        for ref in domain.evidence
                    )
                    matches.append(
                        companies(
                            company, candidate, await observations(work, refs), now
                        )
                    )
                return ResearchReport(
                    objective=request.objective,
                    subject_id=request.subject_id,
                    matches=tuple(matches),
                    status="complete"
                    if any(item.decision == "confirmed" for item in matches)
                    else "partial",
                )
            job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if not job:
                raise ResourceNotFoundError()
            if request.objective == "resolve_job":
                ids = (
                    (request.candidate_id,)
                    if request.candidate_id
                    else await work.jobs.possible_duplicates(job)
                )
                matches = [
                    jobs(job, job_candidate)
                    for identifier in ids
                    if identifier != job.id
                    and (
                        job_candidate := await work.jobs.find(
                            JobReference(job_id=identifier)
                        )
                    )
                ]
                return ResearchReport(
                    objective=request.objective,
                    subject_id=job.id,
                    status="partial",
                    matches=tuple(matches),
                )
            employer = (
                await work.companies.get(job.company_id) if job.company_id else None
            )
            if not employer:
                return ResearchReport(
                    objective=request.objective,
                    subject_id=job.id,
                    status="partial",
                    limitations=("No confirmed employer association.",),
                )
            identity = await company_profile(work, employer, now)
            routes = await work.routes.list_for_company(employer.id, limit=30)
            assessments = tuple(
                [
                    assess_responsibility(
                        job,
                        identity,
                        route,
                        (
                            *await observations(work, route.evidence),
                            *await work.evidence.list_for_subject(route.id),
                        ),
                        now,
                    )
                    for route in routes
                    if route.job_id in {None, job.id}
                ]
            )
            scores: tuple[Relevance, ...] = ()
            if request.objective in {"hiring_relevance", "hiring_intelligence"}:
                known_department_ids = {
                    department.id
                    for department in employer.departments
                    if job.department
                    and department.name.casefold() == job.department.casefold()
                    and department.name in identity.departments
                }
                relevant_routes = {
                    route.id
                    for route in routes
                    if route.department_id in known_department_ids
                }
                scores = tuple(
                    relevance(
                        item,
                        department_matches=item.route_id in relevant_routes,
                        weights=self.settings.research.relevance_weights,
                    )
                    for item in assessments
                )
            return ResearchReport(
                objective=request.objective,
                subject_id=job.id,
                status="complete"
                if any(item.eligible for item in assessments)
                else "partial",
                company_profile=identity,
                classification=classify(job)
                if request.objective == "hiring_intelligence"
                else None,
                responsibilities=assessments,
                relevance=scores,
                limitations=()
                if any(item.eligible for item in assessments)
                else ("No supported route.",),
            )
