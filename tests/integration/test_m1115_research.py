"""Verify classification, private document and evidence work through the real queue."""

import asyncio
import os
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

import httpx
import pytest
from pydantic import HttpUrl

from apps import research_api
from apps.api.main import create_app
from apps.config import Settings, load_settings
from apps.research_api import OWNER
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from engines.research import service as research_service
from providers.research.web_content import ApprovedWebContent
from sdk.core.context import ExecutionContext
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    ResolutionStatus,
    SourcePermission,
    SourceType,
)
from sdk.core.interfaces import ContentRequest, DocumentUpload
from sdk.core.models.companies import CompanyDomain, CompanyIdentity
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import JobPosting
from sdk.research.content import extract_html
from sdk.research.models import ResearchReport
from sdk.storage.models import DocumentAsset

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="run the disposable PostgreSQL suite")


def test_research_workflow_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "synthetic-local-operator-token-12345678"
    options = load_settings(
        env_file=None,
        environ={
            "APP_ENV": "development",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
            "WORKER_ENABLED": "true",
            "WORKFLOW_ADMIN_TOKEN": token,
            "FEATURE_ROLE_CLASSIFICATION": "true",
            "FEATURE_COMPANY_RESEARCH": "true",
            "WEB_EXTRACTION_ENABLED": "true",
            "WEB_APPROVED_HOSTS": '["example.org"]',
            "FEATURE_EVIDENCE_ASSESSMENT": "true",
            "FEATURE_DOCUMENT_PROCESSING": "true",
            "STORAGE_ENABLED": "true",
            "SUPABASE_URL": "https://storage.example.org",
            "SUPABASE_SECRET_KEY": "fixture-not-a-key",
            "SUPABASE_STORAGE_BUCKET": "test-private",
            "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
        },
    )
    retrieved: dict[object, DocumentUpload] = {}

    class Storage:
        def __init__(self, _settings: Settings, _client: httpx.AsyncClient) -> None:
            pass

        async def store_asset(
            self, upload: DocumentUpload, context: ExecutionContext
        ) -> DocumentAsset:
            assert context.user_id == OWNER
            retrieved[upload.document_id] = upload
            return DocumentAsset(
                id=upload.document_id,
                owner_id=OWNER,
                bucket="test-private",
                object_key=f"{OWNER}/{upload.document_id}",
                media_type=upload.media_type,
                size_bytes=len(upload.content),
                created_at=datetime.now(UTC),
                content_hash=sha256(upload.content).hexdigest(),
            )

        async def read(
            self, document_id: object, context: ExecutionContext
        ) -> DocumentUpload | None:
            assert context.user_id == OWNER
            return retrieved.get(document_id)

    monkeypatch.setattr(research_api, "SupabaseStorage", Storage)
    monkeypatch.setattr(research_service, "SupabaseStorage", Storage)

    async def permitted(
        _provider: ApprovedWebContent, request: ContentRequest
    ) -> object:
        return extract_html(
            "<h1>Fictional organization</h1><p>Company publication.</p>",
            str(request.url),
            datetime.now(UTC),
            request.policy,
        )

    monkeypatch.setattr(ApprovedWebContent, "retrieve", permitted)

    async def exercise() -> None:
        db = Database(options)
        worker = WorkflowService(db, options)
        api = create_app(options)
        now = datetime.now(UTC)
        job = JobPosting(title="SOC Analyst L1", first_observed_at=now)
        claim = EvidenceClaim(
            category=ClaimCategory.JOB,
            subject_id=job.id,
            job_id=job.id,
            statement="The fixture lists a SOC analyst vacancy.",
        )
        citation = EvidenceRecord(
            claim=claim,
            source=EvidenceSource(
                url=HttpUrl("https://example.org/careers"),
                source_type=SourceType.OFFICIAL_SITE,
                retrieved_at=now,
                policy=SourcePolicy(permission=SourcePermission.PERMITTED),
            ),
            locator="html:role-title",
            observed_at=now,
            status=EvidenceStatus.SUPPORTED,
        )
        company_id = uuid4()
        company_observation = EvidenceRecord(
            claim=EvidenceClaim(
                category=ClaimCategory.COMPANY_IDENTITY,
                subject_id=company_id,
                statement="Fixture first-party organization.",
            ),
            source=citation.source,
            locator="html:company",
            observed_at=now,
            status=EvidenceStatus.SUPPORTED,
        )
        company = CompanyIdentity(
            id=company_id,
            official_name="Fictional organization",
            website=HttpUrl("https://example.org"),
            status=ResolutionStatus.CONFIRMED,
            evidence=(company_observation.reference(),),
            domains=(
                CompanyDomain(
                    hostname="example.org",
                    status=ResolutionStatus.CONFIRMED,
                    evidence=(company_observation.reference(),),
                ),
            ),
        )
        try:
            async with db.unit_of_work() as work:
                await work.evidence.append(company_observation)
                await work.companies.save(company)
                await work.jobs.save(job)
                await work.evidence.append(citation)
                await work.commit()
            async with (
                api.router.lifespan_context(api),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=api),
                    base_url="http://fixture",
                ) as client,
            ):

                async def execute(path: str, **kwargs: object) -> ResearchReport:
                    headers = {
                        "Authorization": f"Bearer {token}",
                        "Idempotency-Key": uuid4().hex,
                    }
                    if "json" in kwargs:
                        response = await client.post(
                            path, headers=headers, json=kwargs["json"]
                        )
                    else:
                        content = kwargs.get("content")
                        assert isinstance(content, bytes)
                        response = await client.post(
                            path,
                            headers=headers | {"Content-Type": "text/plain"},
                            content=content,
                        )
                    assert response.status_code == 202, response.text
                    work = await worker.claim()
                    assert work and str(work.run.id) == response.json()["run_id"]
                    await worker.execute_claim(work)
                    outcome = await client.get(
                        f"/v1/research/runs/{work.run.id}/result", headers=headers
                    )
                    assert outcome.status_code == 200, outcome.text
                    return ResearchReport.model_validate(outcome.json())

                result = await execute(f"/v1/jobs/{job.id}/classify", json={})
                assert (
                    result.classification
                    and result.classification.department == "cybersecurity"
                )
                response = await client.get(
                    f"/v1/jobs/{job.id}/classification",
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert (
                    response.json()["taxonomy_version"]
                    == result.classification.taxonomy_version
                )
                assessment = await execute(
                    "/v1/research/runs",
                    json={
                        "objective": "assess_claim",
                        "subject_id": str(claim.id),
                    },
                )
                assert (
                    assessment.assessment and assessment.assessment.state == "supported"
                )
                company_result = await execute(
                    "/v1/research/runs",
                    json={
                        "objective": "research_company",
                        "subject_id": str(company_id),
                    },
                )
                assert company_result.status == "complete" and company_result.evidence
                async with db.unit_of_work() as work:
                    assert await work.evidence.get(company_result.evidence[0].id)
                document = await execute(
                    "/v1/documents", content=b"Private research notes."
                )
                assert document.document and document.document_locators == (
                    "text:line:1:offset:0",
                )
                assert "Private research notes" not in document.model_dump_json()
                progress = await client.get(
                    f"/v1/documents/{document.document.id}/status",
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert progress.json()["percent"] == 100
                assert document.documents_processed == 1 and document.source_bytes > 0
                assert (
                    await client.get(f"/v1/documents/{document.document.id}")
                ).status_code == 401
        finally:
            await db.close()

    asyncio.run(exercise(), loop_factory=database_loop)
