"""Coordinate only the approved deterministic recruitment services."""

from datetime import UTC, datetime

import httpx

from apps.config import Settings
from database.connection import Database
from engines.research.contact_intelligence import ContactIntelligence
from engines.research.hiring import company_profile
from providers.research.model_gateway import ModelGateway, local_model_enabled
from sdk.core.context import ExecutionContext
from sdk.core.enums import ReportStatus
from sdk.core.errors import ResourceNotFoundError, WorkflowError
from sdk.core.models.jobs import JobReference
from sdk.core.models.recruitment import APPLICATION_ROUTE_TYPES
from sdk.core.models.reports import ReportLimitation
from sdk.research.agent_plan import PlanProposal, authorize_proposal, plan
from sdk.research.agent_review import Finding, review
from sdk.research.models import ResearchInput
from sdk.workflows.models import TaskResult, evolve


class AgentSupervisor:
    def __init__(
        self, db: Database, settings: Settings, contacts: ContactIntelligence
    ) -> None:
        self.db, self.settings, self.contacts = db, settings, contacts

    def allowed(self, request: ResearchInput) -> bool:
        return (
            request.objective == "agent_research"
            and self.settings.features.agent_research
            and self.contacts.allowed(
                ResearchInput(objective="contact_report", subject_id=request.subject_id)
            )
        )

    async def planning(
        self,
        request: ResearchInput,
        deps: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        if not self.allowed(request) or deps:
            raise ResourceNotFoundError()
        async with self.db.unit_of_work() as work:
            job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if job is None or context.budget is None:
                raise ResourceNotFoundError()
            company = (
                await work.companies.get(job.company_id) if job.company_id else None
            )
            profile = (
                await company_profile(work, company, context.started_at)
                if company
                else None
            )
        approved = plan(
            job.id,
            company_id=job.company_id,
            budget=context.budget,
            has_employer=profile is not None and profile.status == "confirmed_scope",
            evidence=profile.evidence[:20]
            if profile and profile.status == "confirmed_scope"
            else (),
        )
        model = self.settings.ai
        if local_model_enabled(model) and context.budget.max_tokens >= 1024:
            message = (
                "Return collect_routes, review_citations, build_report in order. "
                "Choose official_application when employer identity is missing. "
                "Existing information gaps: " + ", ".join(approved.gaps)
            )
            async with httpx.AsyncClient(
                base_url=str(model.ollama_base_url), trust_env=False
            ) as client:
                proposal = await ModelGateway(client, model.model or "").structured(
                    PlanProposal, message
                )
            approved = authorize_proposal(approved, proposal)
        return TaskResult(agent_plan=approved)

    async def collection(
        self,
        request: ResearchInput,
        deps: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        if not self.allowed(request) or len(deps) != 1:
            raise WorkflowError()
        approved = deps[0].agent_plan
        if (
            approved is None
            or approved.job_id != request.subject_id
            or approved.budget is None
            or approved.budget != context.budget
        ):
            raise WorkflowError()
        snapshot = await self.contacts.report(
            ResearchInput(objective="contact_report", subject_id=approved.job_id),
            context,
        )
        if snapshot.contact_report is None:
            raise WorkflowError()
        application_first = approved.priority == "official_application"
        candidates = sorted(
            snapshot.contact_report.recruitment_routes,
            key=lambda route: (
                (route.route_type in APPLICATION_ROUTE_TYPES) != application_first
            ),
        )
        findings = tuple(
            Finding(route_id=route.id, citations=route.evidence)
            for route in candidates[: approved.budget.max_sources]
        )
        return TaskResult(agent_findings=findings)

    async def verification(
        self,
        request: ResearchInput,
        deps: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        if not self.allowed(request) or len(deps) != 1:
            raise WorkflowError()
        async with self.db.unit_of_work() as work:
            job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if job is None:
                raise ResourceNotFoundError()
            outcomes = []
            for finding in deps[0].agent_findings:
                route = await work.routes.get(finding.route_id)
                records = await work.evidence.list_for_subject(finding.route_id)
                outcomes.append(
                    review(
                        finding,
                        route,
                        records,
                        job.id,
                        job.company_id,
                        datetime.now(UTC),
                    )
                )
        return TaskResult(agent_reviews=tuple(outcomes))

    async def report(
        self,
        request: ResearchInput,
        deps: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        if not self.allowed(request) or len(deps) != 1:
            raise WorkflowError()
        outcome = await self.contacts.report(
            ResearchInput(objective="contact_report", subject_id=request.subject_id),
            context,
        )
        report = outcome.contact_report
        if report is None:
            raise WorkflowError()
        accepted = {
            item.route_id: item.citations
            for item in deps[0].agent_reviews
            if item.accepted
        }

        routes = tuple(
            route
            for route in report.recruitment_routes
            if accepted.get(route.id) == route.evidence
        )
        retained = {route.id for route in routes}
        fallback = next(
            (
                route.url
                for route in routes
                if route.route_type in APPLICATION_ROUTE_TYPES
            ),
            None,
        )
        report = evolve(
            report,
            recruitment_routes=routes,
            verification=tuple(
                item for item in report.verification if item.route_id in retained
            ),
            evidence=tuple(
                dict.fromkeys(ref for route in routes for ref in route.evidence)
            ),
            official_application_fallback=fallback,
            status=ReportStatus.PARTIAL
            if len(routes) != len(report.recruitment_routes)
            else report.status,
            limitations=report.limitations
            + (
                (
                    ReportLimitation(
                        code="independent_review",
                        description="Independent review withheld one or more routes.",
                    ),
                )
                if len(routes) != len(report.recruitment_routes)
                else ()
            ),
        )
        return TaskResult(
            research=evolve(
                outcome,
                objective="agent_research",
                contact_report=report,
                status="partial"
                if report.status == ReportStatus.PARTIAL
                else outcome.status,
                agent_reviews=deps[0].agent_reviews,
                strict_decisions=tuple(
                    item
                    for item in outcome.strict_decisions
                    if item.route_id in retained
                ),
            )
        )
