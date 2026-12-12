"""Durable contact assessment and report assembly."""

from datetime import UTC, datetime, timedelta

import httpx
from pydantic import TypeAdapter, ValidationError

from apps.config import Settings
from database.connection import Database
from engines.research.recruitment import RecruitmentService
from providers.research.mail_validation import DNSMailRouting, ZeroBounceMailboxProvider
from sdk.contacts.strict import StrictDecision, decide
from sdk.contacts.technical import Routing, TechnicalValidation
from sdk.core.context import ExecutionContext
from sdk.core.enums import DeliverabilityStatus, ReportStatus
from sdk.core.errors import ResourceNotFoundError
from sdk.core.models.jobs import JobReference
from sdk.core.models.recruitment import APPLICATION_ROUTE_TYPES, RecruitmentRoute
from sdk.core.models.reports import (
    HiringIntelligenceReport,
    ReportLimitation,
    ReportSummary,
)
from sdk.core.models.verification import DeliverabilityAssessment, VerificationResult
from sdk.core.validation import EmailAddress
from sdk.research.models import ResearchInput, ResearchReport

OBJECTIVES = {"technical_validation", "contact_report"}
EMAIL = TypeAdapter(EmailAddress)


class ContactIntelligence:
    def __init__(
        self, db: Database, settings: Settings, recruitment: RecruitmentService
    ) -> None:
        self.db, self.settings, self.recruitment = db, settings, recruitment

    def allowed(self, request: ResearchInput) -> bool:
        flags = self.settings.features
        return (
            flags.email_validation and flags.contact_ownership
            if request.objective == "technical_validation"
            else flags.contact_reporting
            and flags.recruitment_ranking
            and flags.contact_ownership
            if request.objective == "contact_report"
            else False
        )

    def allowance(self) -> int:
        return 4 if self.settings.security.allow_external_providers else 0

    async def run(
        self, request: ResearchInput, context: ExecutionContext
    ) -> ResearchReport:
        if not self.allowed(request):
            raise ResourceNotFoundError()
        if request.objective == "technical_validation":
            return await self.validate(request, context)
        return await self.report(request, context)

    async def validate(
        self, request: ResearchInput, context: ExecutionContext
    ) -> ResearchReport:
        async with self.db.unit_of_work() as work:
            route = await work.routes.get(request.subject_id)
            history = await work.verification.list_for_route(request.subject_id)
        if not route:
            raise ResourceNotFoundError()
        owner = await self.recruitment.assess(route.id)
        now = datetime.now(UTC)
        routing: Routing = "not_checked"
        syntax = None
        deliverability = DeliverabilityAssessment()
        requests = 0
        cached = False
        limitations = ["technical_check_not_authorized"]
        if owner.state == "authoritative" and route.email:
            try:
                mailbox = EMAIL.validate_python(route.email)
                syntax = True
            except ValidationError:
                syntax = False
            if (
                syntax
                and self.allowance()
                and context.budget
                and context.budget.max_requests >= 4
            ):
                previous = next(
                    (
                        item
                        for item in history
                        if item.mail_routing in {"mx", "implicit_mx"}
                        and item.ownership.evidence
                        == owner.assessment.ownership.evidence
                        and item.deliverability.checked_at
                        and timedelta()
                        <= now - item.deliverability.checked_at
                        <= timedelta(minutes=15)
                    ),
                    None,
                )
                options = self.settings.verification
                if (
                    previous
                    and options.enabled
                    and options.provider
                    == previous.deliverability.provider_id
                    == "zerobounce"
                ):
                    routing, deliverability = (
                        previous.mail_routing,
                        previous.deliverability,
                    )
                    cached = True
                else:
                    routing = await DNSMailRouting(
                        timeout=options.timeout_seconds
                    ).assess(mailbox.rsplit("@", 1)[1])
                    requests = 3
                    if (
                        routing in {"mx", "implicit_mx"}
                        and options.enabled
                        and options.provider == "zerobounce"
                    ):
                        async with httpx.AsyncClient(
                            trust_env=False, timeout=options.timeout_seconds
                        ) as client:
                            provider = ZeroBounceMailboxProvider(
                                options.zerobounce_api_key.get_secret_value(),
                                options.timeout_seconds,
                                client,
                            )
                            deliverability = await provider.assess(mailbox)
                        requests += 1
                if deliverability.status in {
                    DeliverabilityStatus.NOT_CHECKED,
                    DeliverabilityStatus.PROVIDER_UNAVAILABLE,
                    DeliverabilityStatus.UNKNOWN,
                }:
                    limitations = ["mailbox_check_unavailable"]
                else:
                    limitations = []
        check = TechnicalValidation(
            route_id=route.id,
            routing=routing,
            syntax_valid=syntax,
            deliverability=deliverability,
            assessed_at=datetime.now(UTC),
            limitations=tuple(limitations),
            cached=cached,
        )
        return ResearchReport(
            objective=request.objective,
            subject_id=request.subject_id,
            status="complete" if not limitations else "partial",
            contact_ownership=(owner,),
            technical_validation=check,
            strict_decisions=(decide(owner, check, check.assessed_at),),
            requests_consumed=requests,
            limitations=tuple(limitations),
        )

    async def report(
        self, request: ResearchInput, context: ExecutionContext
    ) -> ResearchReport:
        if context.run_id is None:
            raise ResourceNotFoundError()
        ranked, _ = await self.recruitment.run(
            ResearchInput(objective="recruitment_rank", subject_id=request.subject_id),
            context,
        )
        now = datetime.now(UTC)
        verified: list[VerificationResult] = []
        visible: list[RecruitmentRoute] = []
        decisions: list[StrictDecision] = []
        fallback = None
        async with self.db.unit_of_work() as work:
            job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if not job:
                raise ResourceNotFoundError()
            company = (
                await work.companies.get(job.company_id) if job.company_id else None
            )
            ranking = ranked.ranking.routes if ranked.ranking else ()
            owners = {
                item.assessment.route_id: item for item in ranked.contact_ownership
            }
            for entry in ranking:
                route = await work.routes.get(entry.route_id)
                if not route:
                    continue
                if (
                    route.route_type in APPLICATION_ROUTE_TYPES
                    and entry.category == "application_fallback"
                    and route.url
                ):
                    fallback = fallback or route.url
                    visible.append(route)
                    continue
                owner = owners.get(route.id)
                if not route.email or not owner:
                    continue
                history = await work.verification.list_for_route(route.id)
                prior = next(
                    (
                        item
                        for item in history
                        if item.mail_routing != "not_checked"
                        and item.ownership.evidence
                        == owner.assessment.ownership.evidence
                    ),
                    None,
                )
                check = (
                    TechnicalValidation(
                        route_id=route.id,
                        assessed_at=prior.observed_at,
                        routing=prior.mail_routing,
                        syntax_valid=prior.mail_syntax_valid,
                        deliverability=prior.deliverability,
                    )
                    if prior
                    else None
                )
                decision = decide(
                    owner,
                    check,
                    now,
                    job.id if entry.category == "direct_vacancy" else None,
                )
                decisions.append(decision)
                if (
                    decision.eligible
                    and prior
                    and any(ref in route.evidence for ref in prior.provenance.evidence)
                ):
                    visible.append(route)
                    verified.append(prior)
        limitations = (
            (
                ReportLimitation(
                    code="no_strict_contact",
                    description="No recruitment mailbox met the strict policy.",
                ),
            )
            if not verified
            else ()
        )
        report = HiringIntelligenceReport(
            id=context.run_id,
            run_id=context.run_id,
            job=job,
            company=company,
            status=ReportStatus.COMPLETED if verified else ReportStatus.NOT_FOUND,
            summary=ReportSummary(
                overview="Recruitment routes assessed under strict verification policy."
            ),
            recruitment_routes=tuple(visible),
            verification=tuple(verified),
            official_application_fallback=fallback,
            limitations=limitations,
            evidence=tuple(
                dict.fromkeys(ref for route in visible for ref in route.evidence)
            ),
            created_at=now,
        )
        return ResearchReport(
            objective=request.objective,
            subject_id=request.subject_id,
            status="complete",
            contact_report=report,
            strict_decisions=tuple(decisions),
        )
