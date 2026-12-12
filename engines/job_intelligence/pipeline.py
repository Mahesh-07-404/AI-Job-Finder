"""Run the bounded extraction, normalization and company resolution stages."""

import asyncio
from collections import OrderedDict
from datetime import UTC, datetime
from time import monotonic, perf_counter
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import HttpUrl

from apps.config import Settings
from database.connection import Database
from providers.jobs.public_ats import SourceUnavailable, retrieve, retrieve_official
from sdk.company.resolver import EmployerObservation, resolve_company
from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.errors import ProviderUnavailableError
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.jobs.extraction import Extraction, extract
from sdk.jobs.normalization import clean, normalize
from sdk.jobs.report import AnalysisInput, JobIntelligenceReport
from sdk.jobs.resolver import ResolvedInput, resolve, validate_url
from sdk.observability.logger import get_logger
from sdk.observability.metrics import get_metrics
from sdk.observability.tracing import span


class JobPipeline:
    def __init__(self, database: Database, settings: Settings) -> None:
        self.database, self.settings = database, settings
        self.network = asyncio.Semaphore(settings.workflow.job_max_concurrent_requests)
        self.cache: OrderedDict[str, tuple[float, datetime, dict[str, Any], str]] = (
            OrderedDict()
        )
        self.log = get_logger("workflow")

    def reference(self, payload: AnalysisInput) -> ResolvedInput:
        return resolve(
            payload,
            approved_careers_hosts=self.settings.workflow.job_approved_careers_hosts,
        )

    async def _extract(self, data: AnalysisInput, ref: ResolvedInput) -> Extraction:
        options = self.settings.workflow
        if not self.settings.security.allow_external_providers:
            return extract(data, ref)
        retryable = False
        if ref.platform == "official_careers" and ref.canonical_url:
            try:
                async with self.network:
                    body, url = await retrieve_official(
                        ref.canonical_url,
                        timeout_seconds=options.job_request_timeout_seconds,
                        max_bytes=options.job_max_response_bytes,
                        redirects=options.job_max_redirects,
                    )
                return extract(data, ref, body=body, page_url=url)
            except SourceUnavailable as error:
                retryable = error.retryable
        if ref.access == "public_api" and ref.canonical_url:
            cached = self.cache.get(ref.canonical_url)
            if cached and cached[0] > monotonic():
                self.cache.move_to_end(ref.canonical_url)
                return extract(
                    data,
                    ref,
                    api_data=cached[2],
                    page_url=cached[3],
                    observed_at=cached[1],
                ).model_copy(update={"cached": True})
            try:
                async with self.network:
                    result = await retrieve(
                        ref,
                        timeout_seconds=options.job_request_timeout_seconds,
                        max_bytes=options.job_max_response_bytes,
                        redirects=options.job_max_redirects,
                    )
                observed = datetime.now(UTC)
                if options.job_source_cache_ttl_seconds:
                    # Cache public posting facts without body or application details.
                    safe = {
                        k: v
                        for k, v in result.fields.items()
                        if k
                        in {
                            "title",
                            "location",
                            "employment",
                            "workplace",
                            "department",
                            "published",
                        }
                    }
                    if (
                        safe
                        and not result.fields.get("description")
                        and not result.fields.get("apply_url")
                    ):
                        self.cache[ref.canonical_url] = (
                            monotonic() + options.job_source_cache_ttl_seconds,
                            observed,
                            safe,
                            result.url,
                        )
                        self.cache.move_to_end(ref.canonical_url)
                        while len(self.cache) > 32:
                            self.cache.popitem(last=False)
                return extract(
                    data,
                    ref,
                    api_data=result.fields,
                    page_url=result.url,
                    observed_at=observed,
                )
            except SourceUnavailable as error:
                retryable = error.retryable
        fallback = extract(data, ref)
        if retryable and not fallback.fields:
            raise ProviderUnavailableError()
        if ref.access == "public_api" or ref.platform == "official_careers":
            return fallback.model_copy(
                update={
                    "limitations": fallback.limitations
                    + ("Live posting retrieval was unavailable.",)
                }
            )
        return fallback

    async def analyze(
        self, payload: AnalysisInput, report_id: UUID
    ) -> JobIntelligenceReport:
        started = perf_counter()
        stage = started
        with span("job.url.resolve", component="workflow"):
            ref = self.reference(payload)
        self.log.info("job.url.resolved", status=ref.access)
        get_metrics().job_stage("resolution", ref.access, perf_counter() - stage)
        stage = perf_counter()
        with span("job.extraction", component="workflow"):
            extraction = await self._extract(payload, ref)
        self.log.info("job.extraction.completed", status=extraction.outcome)
        get_metrics().job_stage(
            "extraction", extraction.outcome, perf_counter() - stage
        )
        stage = perf_counter()
        with span("job.normalization", component="workflow"):
            job = normalize(ref, extraction)
        get_metrics().job_stage(
            "normalization", "complete" if job else "partial", perf_counter() - stage
        )
        stage = perf_counter()
        name = job.company_name if job else clean(extraction.fields.get("company"), 300)
        records = field_evidence(extraction, job.id if job else None, report_id)
        existing: tuple[CompanyIdentity, ...] = ()
        if name and self.settings.features.company_resolution:
            async with self.database.unit_of_work() as work:
                existing = await work.companies.find_by_name(name, limit=5)
        with span("company.resolution", component="workflow"):
            observations: tuple[EmployerObservation, ...] = ()
            if self.settings.features.company_resolution and name and ref.canonical_url:
                official = official_observation(extraction, name, ref.canonical_url)
                if official:
                    observations = (official,)
                    records += (official.evidence,)
            company = resolve_company(
                name, ref.canonical_url, observations=observations, existing=existing
            )
        self.log.info("company.resolution.completed", status=company.state)
        get_metrics().job_stage("company", company.state, perf_counter() - stage)
        status: Literal["complete", "partial", "unavailable"] = (
            "unavailable"
            if not extraction.fields
            else (
                "complete"
                if extraction.outcome == "complete" and company.employer
                else "partial"
            )
        )
        get_metrics().job_stage("total", status, perf_counter() - started)
        return JobIntelligenceReport(
            id=report_id,
            status=status,
            job=job,
            source=ref,
            company=company,
            evidence=records,
            limitations=extraction.limitations + company.limitations,
        )


def field_evidence(
    data: Extraction,
    job_id: UUID | None,
    report_id: UUID,
) -> tuple[EvidenceRecord, ...]:
    source_kind = (
        SourceType.USER_PROVIDED
        if data.origin == "user_provided"
        else SourceType.JOB_POSTING
    )
    source = EvidenceSource(
        source_type=source_kind,
        url=HttpUrl(data.source_url) if data.source_url else None,
        retrieved_at=data.observed_at,
        content_hash=data.content_hash,
        policy=SourcePolicy(permission=SourcePermission.PERMITTED, basis=data.origin),
    )
    return tuple(
        EvidenceRecord(
            source=source,
            claim=EvidenceClaim(
                category=ClaimCategory.JOB,
                statement=f"Posting supplied {field}.",
                subject_id=job_id or report_id,
                job_id=job_id,
            ),
            observed_at=data.observed_at,
            locator=locator,
            status=EvidenceStatus.UNKNOWN
            if data.origin == "user_provided"
            else EvidenceStatus.SUPPORTED,
        )
        for field, locator in data.locators.items()
    )


def official_observation(
    data: Extraction, name: str, job_url: str
) -> EmployerObservation | None:
    if data.origin != "official_page" or not data.source_url:
        return None
    try:
        site = validate_url(data.fields.get("company_website_claim", ""))
        careers = clean(data.fields.get("careers_route"), 2048)
        source = validate_url(data.source_url)
    except (TypeError, ValueError):
        return None
    host = urlsplit(site).hostname
    if not host or urlsplit(source).hostname != host or source != validate_url(job_url):
        return None
    # A configured first-party host states the organization and links its own domain.
    identity = uuid5(
        NAMESPACE_URL, f"company:{host}:{' '.join(name.casefold().split())}"
    )
    record = EvidenceRecord(
        source=EvidenceSource(
            url=HttpUrl(source),
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=data.observed_at,
            content_hash=data.content_hash,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        claim=EvidenceClaim(
            category=ClaimCategory.COMPANY_IDENTITY,
            subject_id=identity,
            statement=f"{name} hires for {job_url}",
        ),
        observed_at=data.observed_at,
        locator="json_ld:hiringOrganization",
        excerpt=careers,
        status=EvidenceStatus.SUPPORTED,
    )
    return EmployerObservation(
        company_name=name,
        website=site,
        careers_url=careers,
        linked_job_url=job_url,
        evidence=record,
    )
