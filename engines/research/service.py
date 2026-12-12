"""Submit internal-record research objectives within local policy and budget."""

import asyncio
from datetime import UTC, datetime
from hashlib import sha256
from time import perf_counter
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from apps.config import Settings
from apps.document_parser import parse_isolated
from database.connection import Database
from providers.jobs.public_ats import SourceUnavailable
from providers.research.web_content import ApprovedWebContent
from providers.search.web import WebSearchAdapter
from sdk.core.context import ExecutionContext
from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.errors import RepositoryError, ResourceNotFoundError
from sdk.core.interfaces import ContentRequest
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceReference,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import JobReference
from sdk.evidence.assessment import assess
from sdk.jobs.classification import classify
from sdk.observability.logger import get_logger
from sdk.observability.tracing import span
from sdk.research.models import ResearchInput, ResearchReport
from sdk.research.search import SearchGateway, organization_queries
from sdk.storage.adapters.supabase import SupabaseStorage
from sdk.storage.models import DocumentAsset
from sdk.storage.processing import DocumentProcessingError, ParsedDocument


class ResearchService:
    def __init__(self, db: Database, settings: Settings) -> None:
        self.db, self.settings = db, settings
        options = settings.research
        self.content = ApprovedWebContent(
            options.web_approved_hosts,
            max_bytes=options.web_max_response_bytes,
            redirects=options.web_max_redirects,
            timeout=options.web_request_timeout_seconds,
            concurrency=options.web_max_concurrent_requests,
        )
        self.log = get_logger("workflow")

    def allowed(self, request: ResearchInput) -> bool:
        flags = self.settings.features
        return {
            "classify_job": flags.role_classification,
            "research_company": flags.company_research,
            "process_document": flags.document_processing
            and self.settings.storage.enabled,
            "assess_claim": flags.evidence_assessment,
        }.get(request.objective, False)

    async def run(
        self, request: ResearchInput, context: ExecutionContext
    ) -> ResearchReport:
        if not self.allowed(request):
            raise ResourceNotFoundError()
        started = perf_counter()
        with span(
            "research.execute",
            attributes={"operation": request.objective},
            component="workflow",
        ):
            if request.objective == "classify_job":
                output = await self._classification(request)
            elif request.objective == "assess_claim":
                output = await self._assess(request)
            elif request.objective == "process_document":
                output = await self._document(request, context)
            else:
                output = await self._company(request, context)
        self.log.info(
            "research.completed", status=output.status, outcome=request.objective
        )
        return output.model_copy(
            update={"elapsed_milliseconds": round((perf_counter() - started) * 1000)}
        )

    @staticmethod
    def report(request: ResearchInput, **fields: Any) -> ResearchReport:
        return ResearchReport.model_validate(
            request.model_dump(
                exclude={"candidate_id", "force_reindex", "automated", "draft_type"}
            )
            | fields
        )

    async def _classification(self, request: ResearchInput) -> ResearchReport:
        async with self.db.unit_of_work() as work:
            job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if not job:
                raise ResourceNotFoundError()
            records = [
                await work.evidence.get(ref.record_id) for ref in job.evidence[-50:]
            ]
        citations: dict[str, tuple[EvidenceReference, ...]] = {}
        for record in records:
            if record and record.locator and record.claim.job_id == job.id:
                field = record.claim.statement.removeprefix(
                    "Posting supplied "
                ).removesuffix(".")
                if field in {"title", "department", "responsibilities"}:
                    citations[field] = (*citations.get(field, ()), record.reference())
        result = classify(job, citations)
        return self.report(
            request,
            status="partial" if result.limitations else "complete",
            classification=result,
            limitations=result.limitations,
        )

    async def _assess(self, request: ResearchInput) -> ResearchReport:
        async with self.db.unit_of_work() as work:
            records = await work.evidence.list_for_claim(request.subject_id, limit=100)
        if not records:
            raise ResourceNotFoundError()
        result = assess(records[0].claim, records, datetime.now(UTC))
        return self.report(
            request,
            status="complete" if result.state == "supported" else "partial",
            assessment=result,
            limitations=result.reasons,
        )

    async def read_document(
        self, document_id: UUID, context: ExecutionContext
    ) -> tuple[DocumentAsset, ParsedDocument | None]:
        if context.user_id is None:
            raise ResourceNotFoundError()
        async with self.db.unit_of_work() as work:
            asset = await work.documents.get(document_id, context.user_id)
        if not asset:
            raise ResourceNotFoundError()
        async with httpx.AsyncClient(trust_env=False) as client:
            upload = await SupabaseStorage(self.settings, client).read(
                asset.id, context
            )
        if (
            not upload
            or sha256(upload.content).hexdigest() != asset.content_hash
            or len(upload.content) != asset.size_bytes
        ):
            raise RepositoryError()
        options, budget = self.settings.storage, context.budget
        seconds = min(
            options.processing_timeout_seconds,
            budget.max_duration_seconds if budget else 1,
        )
        try:
            parsed = await asyncio.to_thread(
                parse_isolated,
                upload.content,
                asset.media_type,
                max_bytes=options.max_file_size_mb * 1024 * 1024,
                max_pages=options.max_pages,
                timeout=seconds,
            )
        except DocumentProcessingError:
            return asset, None
        return asset, parsed

    async def _document(
        self, request: ResearchInput, context: ExecutionContext
    ) -> ResearchReport:
        asset, parsed = await self.read_document(request.subject_id, context)
        if parsed is None:
            return self.report(
                request,
                status="unavailable",
                document=asset,
                limitations=("Document parser failed or exceeded its deadline.",),
            )
        options = self.settings.storage
        received = datetime.now(UTC)
        source = EvidenceSource(
            source_type=SourceType.USER_PROVIDED,
            retrieved_at=received,
            content_hash=asset.content_hash,
            policy=SourcePolicy(
                permission=SourcePermission.PERMITTED,
                basis="Owner-provided private document.",
            ),
        )
        claim = EvidenceClaim(
            category=ClaimCategory.DOCUMENT,
            subject_id=asset.id,
            statement="The private document contains extractable text.",
        )
        records = tuple(
            EvidenceRecord(
                claim=claim,
                source=source,
                locator=item.locator,
                observed_at=received,
                status=EvidenceStatus.UNKNOWN,
            )
            for item in parsed.sections[:25]
        )
        return self.report(
            request,
            status="partial" if parsed.limitations else "complete",
            document=asset,
            evidence=records,
            document_locators=tuple(s.locator for s in parsed.sections),
            page_count=parsed.page_count,
            source_bytes=asset.size_bytes,
            requests_consumed=2,
            documents_processed=1,
            pages_processed=min(parsed.page_count or 0, options.max_pages),
            limitations=parsed.limitations,
        )

    async def _company(
        self, request: ResearchInput, context: ExecutionContext
    ) -> ResearchReport:
        async with self.db.unit_of_work() as work:
            company = await work.companies.get(request.subject_id)
        if not company:
            raise ResourceNotFoundError()
        options = self.settings.research
        host = next(
            (
                domain.hostname
                for domain in company.domains
                if domain.status == "confirmed"
            ),
            None,
        )
        batch = None
        budget = context.budget
        if (
            options.enabled
            and options.search_provider
            and company.official_name
            and self.settings.security.allow_external_providers
            and budget
        ):
            key = (
                options.brave_search_api_key
                if options.search_provider == "brave"
                else options.tavily_api_key
            )
            async with httpx.AsyncClient(trust_env=False) as client:
                gateway = SearchGateway(
                    WebSearchAdapter(
                        options.search_provider, key.get_secret_value(), client
                    ),
                    max_queries=options.search_max_queries_per_run,
                    max_results=options.search_max_results,
                    timeout=options.search_timeout_seconds,
                )
                batch = await gateway.discover(
                    organization_queries(company.official_name, host),
                    context,
                    (host,) if host else (),
                )
        records: tuple[EvidenceRecord, ...] = ()
        requests = batch.requests if batch else 0
        source_bytes = 0
        destinations = tuple(
            dict.fromkeys(
                str(url) for url in (company.careers_url, company.website) if url
            )
        )
        if batch:
            destinations += tuple(str(hit.url) for hit in batch.candidates)
        redirect_cost = options.web_max_redirects + 1
        if (
            host
            and options.web_extraction_enabled
            and self.settings.security.allow_external_providers
            and budget
            and requests + redirect_cost <= budget.max_requests
            and budget.max_sources > 0
        ):
            for url in destinations:
                if (
                    urlsplit(url).hostname != host
                    or host not in options.web_approved_hosts
                ):
                    continue
                try:
                    requests += redirect_cost
                    extracted = await self.content.retrieve(
                        ContentRequest.model_validate(
                            {
                                "url": url,
                                "policy": SourcePolicy(
                                    permission=SourcePermission.PERMITTED,
                                    basis="Approved host and verified company domain.",
                                ),
                            }
                        )
                    )
                except SourceUnavailable:
                    break
                source_bytes = extracted.source_bytes
                if extracted.sections:
                    section = extracted.sections[0]
                    claim = EvidenceClaim(
                        category=ClaimCategory.COMPANY_IDENTITY,
                        subject_id=company.id,
                        statement="The verified site contains organizational content.",
                    )
                    records = (
                        EvidenceRecord(
                            claim=claim,
                            source=extracted.source,
                            locator=section.locator,
                            observed_at=extracted.source.retrieved_at,
                            status=EvidenceStatus.SUPPORTED,
                        ),
                    )
                break
        return self.report(
            request,
            status="complete" if records else "partial",
            evidence=records,
            candidates_considered=len(batch.candidates) if batch else 0,
            requests_consumed=requests,
            search_requests=batch.requests if batch else 0,
            source_bytes=source_bytes,
            limitations=()
            if records
            else ("No approved first-party content was retrieved.",),
        )
