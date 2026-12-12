"""Compose recruitment graph, ranking, publication and ownership objectives."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from apps.config import Settings
from database.connection import Database
from database.unit_of_work import UnitOfWork
from engines.research.hiring import company_profile, observations
from providers.research.public_contacts import OfficialRecruitmentProvider
from sdk.company.entity_resolution import permitted_record
from sdk.company.hiring_graph import GraphEdge, GraphNode, NodeKind, Relation, build
from sdk.company.intelligence import CompanyProfile
from sdk.company.relevance import relevance
from sdk.company.responsibility import Responsibility, assess_responsibility
from sdk.company.route_ranking import rank_routes
from sdk.contacts.ownership import (
    ContactOwnership,
    ContactPublication,
    ownership,
    publication,
)
from sdk.contacts.providers import ContactGateway, ContactRequest
from sdk.core.context import ExecutionContext
from sdk.core.enums import ClaimCategory
from sdk.core.errors import ResourceNotFoundError
from sdk.core.models.evidence import EvidenceReference
from sdk.core.models.jobs import JobPosting, JobReference
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.jobs.classification import classify
from sdk.jobs.resolver import validate_url
from sdk.research.models import ResearchInput, ResearchReport

OBJECTIVES = frozenset(
    {
        "hiring_graph",
        "recruitment_rank",
        "recruitment_discover",
        "contact_ownership",
        "recruitment_intelligence",
    }
)


class RecruitmentService:
    def __init__(self, db: Database, settings: Settings) -> None:
        self.db, self.settings = db, settings
        policy = settings.research
        self.gateway = ContactGateway(
            OfficialRecruitmentProvider(
                policy.contact_approved_hosts,
                timeout=policy.contact_provider_timeout_seconds,
                max_bytes=min(policy.web_max_response_bytes, 5_000_000),
                redirects=policy.web_max_redirects,
            ),
            policy.contact_approved_hosts,
            policy.web_max_redirects + 1,
        )

    def allowed(self, request: ResearchInput) -> bool:
        flags = self.settings.features
        return {
            "hiring_graph": flags.hiring_graph,
            "recruitment_rank": flags.recruitment_ranking,
            "recruitment_discover": flags.published_contact_discovery,
            "contact_ownership": flags.contact_ownership,
            "recruitment_intelligence": flags.recruitment_ranking
            and flags.hiring_graph
            and flags.contact_ownership,
        }.get(request.objective, False)

    def network_allowed(self) -> bool:
        return (
            self.settings.features.contact_providers
            and self.settings.features.published_contact_discovery
            and self.settings.security.allow_external_providers
        )

    def request_allowance(self) -> int:
        opts = self.settings.research
        return min(
            opts.contact_discovery_max_requests,
            opts.contact_discovery_max_sources * (opts.web_max_redirects + 1),
        )

    async def _discover(
        self, job: JobPosting, company: CompanyProfile, context: ExecutionContext
    ) -> tuple[tuple[ContactPublication, ...], int, str]:
        if (
            not self.network_allowed()
            or not context.budget
            or company.status != "confirmed_scope"
        ):
            return (), 0, "unsupported"
        opts = self.settings.research
        candidates: list[tuple[str, UUID | None]] = []
        if job.canonical_url:
            candidates.append((str(job.canonical_url), job.id))
        if company.careers_url:
            candidates.append((str(company.careers_url), None))
        found: dict[object, ContactPublication] = {}
        remaining = min(context.budget.max_requests, self.request_allowance())
        requests = 0
        state = "not_found"
        # Only known, already resolved sources. No crawl or search-by-address.
        for url, job_scope in candidates[
            : min(opts.contact_discovery_max_sources, context.budget.max_sources)
        ]:
            if remaining < opts.web_max_redirects + 1:
                break
            canonical = validate_url(url)
            host = urlsplit(canonical).hostname
            if not host or host not in company.official_domains:
                continue
            if job_scope:
                async with self.db.unit_of_work() as work:
                    if not await self._employer_binding(
                        work, job, company, context.started_at
                    ):
                        continue
            result = await self.gateway.collect(
                ContactRequest.model_validate(
                    {
                        "company_id": company.company_id,
                        "job_id": job_scope,
                        "official_host": host,
                        "url": canonical,
                    }
                ),
                context,
            )
            remaining -= result.request_allowance
            requests += result.request_allowance
            if result.state in {"unavailable", "unsupported"} and not found:
                state = result.state
            for item in result.observations:
                retained = publication(item)
                found.setdefault(retained.route.id, retained)
        return tuple(found.values()), requests, "found" if found else state

    async def _employer_binding(
        self,
        work: UnitOfWork,
        job: JobPosting,
        company: CompanyProfile,
        now: datetime,
    ) -> tuple[EvidenceReference, ...]:
        if company.status != "confirmed_scope":
            return ()
        records = await observations(work, company.evidence + job.evidence)
        result = []
        for record in records:
            if (
                record.claim.category != ClaimCategory.COMPANY_IDENTITY
                or record.claim.subject_id != company.company_id
                or not record.source.url
                or urlsplit(str(record.source.url)).hostname
                not in company.official_domains
                or not permitted_record(record, now, age_days=90)
            ):
                continue
            _, marker, url = record.claim.statement.partition(" hires for ")
            exact = bool(marker and job.canonical_url and url == str(job.canonical_url))
            if record.claim.job_id == job.id or exact:
                result.append(record.reference())
        return tuple(result)

    async def assess(self, route_id: UUID) -> ContactOwnership:
        async with self.db.unit_of_work() as work:
            route = await work.routes.get(route_id)
            if not route:
                raise ResourceNotFoundError()
            company = await work.companies.get(route.company_id)
            now = datetime.now(UTC)
            profile = await company_profile(work, company, now) if company else None
            records = await work.evidence.list_for_subject(route.id)
            return ownership(route, profile, records, now)

    async def run(
        self, request: ResearchInput, context: ExecutionContext
    ) -> tuple[ResearchReport, tuple[ContactPublication, ...]]:
        if not self.allowed(request):
            raise ResourceNotFoundError()
        if request.objective == "contact_ownership":
            result = await self.assess(request.subject_id)
            return ResearchReport(
                objective=request.objective,
                subject_id=request.subject_id,
                status="complete" if result.state == "authoritative" else "partial",
                contact_ownership=(result,),
                limitations=result.limitations,
            ), ()
        now = datetime.now(UTC)
        async with self.db.unit_of_work() as work:
            job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if not job:
                raise ResourceNotFoundError()
            employer = (
                await work.companies.get(job.company_id) if job.company_id else None
            )
            profile = await company_profile(work, employer, now) if employer else None
        publications: tuple[ContactPublication, ...] = ()
        access: str | None = None
        requests = 0
        if profile and request.objective in {
            "recruitment_discover",
            "recruitment_intelligence",
        }:
            publications, requests, access = await self._discover(job, profile, context)
        async with self.db.unit_of_work() as work:
            return await self._report(
                work, request, job, profile, publications, requests, access
            ), publications

    async def _organization_nodes(
        self,
        work: UnitOfWork,
        job: JobPosting,
        profile: CompanyProfile,
        now: datetime,
    ) -> tuple[tuple[GraphNode, GraphEdge], ...]:
        company = await work.companies.get(profile.company_id)
        if not company or profile.status != "confirmed_scope":
            return ()
        result: list[tuple[GraphNode, GraphEdge]] = []
        for department in company.departments[:20]:
            if department.name not in profile.departments:
                continue
            proofs = tuple(
                record.reference()
                for record in await observations(work, department.evidence)
                if record.claim.subject_id == company.id
                and permitted_record(record, now, age_days=90)
                and record.claim.statement == f"Department: {department.name}"
            )
            if proofs and department.id != company.id:
                node = GraphNode(
                    id=department.id, kind="department", label=department.name[:200]
                )
                result.append(
                    (
                        node,
                        GraphEdge(
                            source=company.id,
                            target=node.id,
                            relation="company_department",
                            state="supported",
                            evidence=proofs,
                        ),
                    )
                )
        relations: dict[str, tuple[NodeKind, Relation]] = {
            "parent": ("parent_organization", "parent_organization"),
            "subsidiary": ("subsidiary", "subsidiary"),
            "recruitment_agency": ("authorized_agency", "authorized_agency"),
        }
        for link in company.relationships[:15]:
            if (
                link.status != "confirmed"
                or link.relationship.value not in profile.relationship_labels
            ):
                continue
            expected = (
                f"{link.relationship.value} relationship to {link.related_company_id}"
            )
            proof = tuple(
                record.reference()
                for record in await observations(work, link.evidence)
                if record.claim.statement == expected
                and record.claim.subject_id == company.id
                and permitted_record(record, now, age_days=90)
            )
            related = (
                await work.companies.get(link.related_company_id) if proof else None
            )
            if related:
                kind, relation = relations[link.relationship.value]
                node = GraphNode(
                    id=related.id,
                    kind=kind,
                    label=(
                        (
                            related.official_name
                            if related.status == "confirmed"
                            else None
                        )
                        or kind.replace("_", " ")
                    )[:200],
                )
                result.append(
                    (
                        node,
                        GraphEdge(
                            source=company.id,
                            target=node.id,
                            relation=relation,
                            state="supported",
                            evidence=proof,
                        ),
                    )
                )
        role = classify(job)
        if role.role_family != "unknown":
            node = GraphNode(
                id=uuid5(NAMESPACE_URL, f"job-role:{job.id}:{role.role_family}"),
                kind="role_family",
                label=role.role_family,
            )
            result.append(
                (node, GraphEdge(source=job.id, target=node.id, relation="role_family"))
            )
        return tuple(result)

    async def _report(
        self,
        work: UnitOfWork,
        request: ResearchInput,
        job: JobPosting,
        profile: CompanyProfile | None,
        publications: Sequence[ContactPublication],
        requests: int,
        access: str | None,
    ) -> ResearchReport:
        now = datetime.now(UTC)
        visible: dict[object, RecruitmentRoute] = {}
        roles: list[Responsibility] = []
        same_department: set[UUID] = set()
        contact_results = []
        mandated = set()
        binding = (
            await self._employer_binding(work, job, profile, now) if profile else ()
        )
        if profile:
            employer = await work.companies.get(profile.company_id)
            if job.department and employer:
                same_department = {
                    entry.id
                    for entry in employer.departments
                    if entry.name in profile.departments
                    and entry.name.casefold() == job.department.casefold()
                }
            routes = await work.routes.list_for_job_scope(
                profile.company_id, job.id, limit=30
            )
            retrieved = {item.route.id: item for item in publications}
            for route in routes:
                visible[route.id] = route
            for item in publications:
                visible[item.route.id] = item.route
            for route in visible.values():
                historical = await work.evidence.list_for_subject(route.id)
                sighting = retrieved.get(route.id)
                if route.email:
                    proofs = (
                        (*historical, sighting.evidence) if sighting else historical
                    )
                    result = ownership(route, profile, proofs, now)
                    contact_results.append(result)
                    if result.state == "authoritative":
                        vacancy = bool(binding and route.job_id == job.id)
                        roles.append(
                            Responsibility(
                                job_id=job.id,
                                company_id=profile.company_id,
                                route_id=route.id,
                                role="vacancy_recruitment"
                                if vacancy
                                else "general_recruitment",
                                vacancy_scoped=vacancy,
                                eligible=True,
                                evidence=result.assessment.ownership.evidence,
                                assessed_at=now,
                                freshness="current",
                            )
                        )
                    elif result.state == "conflicting":
                        roles.append(
                            Responsibility(
                                job_id=job.id,
                                company_id=profile.company_id,
                                route_id=route.id,
                                contradictions=result.assessment.ownership.contradictions,
                                assessed_at=now,
                            )
                        )
                    continue
                proofs = (*await observations(work, route.evidence), *historical)
                role = assess_responsibility(job, profile, route, proofs, now)
                roles.append(role)
                for record in proofs:
                    if (
                        route.url
                        and record.claim.subject_id == route.id
                        and record.claim.job_id == job.id
                        and record.claim.category == ClaimCategory.RECRUITMENT_ROUTE
                        and record.claim.statement
                        == f"Applications required through portal: {route.url}"
                        and record.source.url
                        and urlsplit(str(record.source.url)).hostname
                        in profile.official_domains
                        and permitted_record(record, now, age_days=30)
                    ):
                        mandated.add(route.id)
        items = tuple(visible.values())
        graph = build(
            job,
            profile,
            items,
            tuple(roles),
            employer_evidence=binding,
            max_nodes=self.settings.research.hiring_graph_max_nodes,
            extensions=await self._organization_nodes(work, job, profile, now)
            if profile
            else (),
        )
        ranked = rank_routes(
            items,
            tuple(
                relevance(
                    role,
                    weights=self.settings.research.relevance_weights,
                    department_matches=visible[role.route_id].department_id
                    in same_department,
                )
                for role in roles
            ),
            mandated_portals=frozenset(mandated),
            limit=self.settings.research.recruitment_max_routes,
        )
        status: Literal["complete", "partial", "unavailable"] = (
            "complete" if ranked.routes else "partial"
        )
        if request.objective == "recruitment_discover":
            status = "complete" if publications else "partial"
        return ResearchReport(
            objective=request.objective,
            subject_id=job.id,
            status=status,
            graph=graph,
            ranking=ranked,
            responsibilities=tuple(roles),
            contact_ownership=tuple(contact_results),
            discovery_status=access
            or ("unsupported" if request.objective == "recruitment_discover" else None),
            requests_consumed=requests,
            limitations=()
            if status == "complete"
            else ("No sufficiently supported route for this objective.",),
        )
