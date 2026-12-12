"""Verify private retrieval and durable hiring reports on disposable PostgreSQL."""

import asyncio
import os
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import HttpUrl

from apps.api.main import create_app
from apps.config import Settings, load_settings
from apps.research_api import OWNER
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from engines.research import service as research_service
from sdk.core.context import ExecutionContext
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    ResolutionStatus,
    SourcePermission,
    SourceType,
)
from sdk.core.interfaces import DocumentUpload
from sdk.core.models.companies import CompanyDomain, CompanyIdentity
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import JobPosting
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.storage.models import DocumentAsset
from sdk.workflows.models import State

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(
    not PORT, reason="run the disposable pgvector PostgreSQL suite"
)


def test_index_retrieve_and_hiring_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    operator = "fixture-hiring-operator-token-0000000"
    document_id = uuid4()
    body = b"Fictional security operations handbook.\nEscalation policy."
    settings = load_settings(
        env_file=None,
        environ={
            "APP_ENV": "development",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
            "WORKER_ENABLED": "true",
            "WORKFLOW_ADMIN_TOKEN": operator,
            "FEATURE_ENTITY_RESOLUTION": "true",
            "FEATURE_KNOWLEDGE_RETRIEVAL": "true",
            "FEATURE_COMPANY_INTELLIGENCE": "true",
            "FEATURE_RECRUITMENT_RESPONSIBILITY": "true",
            "FEATURE_HIRING_RELEVANCE": "true",
            "STORAGE_ENABLED": "true",
            "SUPABASE_URL": "https://storage.example.org",
            "SUPABASE_SECRET_KEY": "fixture",
            "SUPABASE_STORAGE_BUCKET": "fixture-private",
            "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
        },
    )

    class Storage:
        def __init__(self, _settings: Settings, _client: httpx.AsyncClient) -> None:
            pass

        async def read(
            self, identifier: UUID, context: ExecutionContext
        ) -> DocumentUpload | None:
            assert context.user_id == OWNER and identifier == document_id
            return DocumentUpload(
                document_id=identifier, content=body, media_type="text/plain"
            )

    monkeypatch.setattr(research_service, "SupabaseStorage", Storage)

    async def exercise() -> None:
        db = Database(settings)
        worker = WorkflowService(db, settings)
        api = create_app(settings)
        now = datetime.now(UTC)
        company_id, route_id = uuid4(), uuid4()
        vacancy = JobPosting(
            title="Security Engineer", first_observed_at=now, company_id=company_id
        )
        root = HttpUrl("https://example.org/")
        application = HttpUrl("https://example.org/apply")
        source = EvidenceSource(
            url=root,
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=now,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        )
        identity = EvidenceRecord(
            claim=EvidenceClaim(
                category=ClaimCategory.COMPANY_IDENTITY,
                subject_id=company_id,
                statement="Fiction Labs is the official organization.",
            ),
            source=source,
            status=EvidenceStatus.SUPPORTED,
            locator="company",
            observed_at=now,
        )
        route_proof = EvidenceRecord(
            claim=EvidenceClaim(
                category=ClaimCategory.RECRUITMENT_ROUTE,
                subject_id=route_id,
                job_id=vacancy.id,
                statement=f"Official application URL: {application}",
            ),
            source=source,
            status=EvidenceStatus.SUPPORTED,
            locator="job:apply",
            observed_at=now,
        )
        other = CompanyIdentity(official_name="Fiction Labs Ltd.")
        alias_id = uuid4()
        bindings = tuple(
            EvidenceRecord(
                claim=EvidenceClaim(
                    category=ClaimCategory.DOMAIN_OWNERSHIP,
                    subject_id=identifier,
                    statement="Official employer domain: example.org",
                ),
                source=source,
                status=EvidenceStatus.SUPPORTED,
                locator="site:ownership",
                observed_at=now,
            )
            for identifier in (company_id, alias_id)
        )
        try:
            async with db.unit_of_work() as work:
                await work.evidence.append(identity)
                for binding in bindings:
                    await work.evidence.append(binding)
                await work.companies.save(
                    CompanyIdentity(
                        id=company_id,
                        official_name="Fiction Labs",
                        status=ResolutionStatus.CONFIRMED,
                        evidence=(identity.reference(),),
                        domains=(
                            CompanyDomain(
                                hostname="example.org",
                                status=ResolutionStatus.CONFIRMED,
                                evidence=(
                                    identity.reference(),
                                    bindings[0].reference(),
                                ),
                            ),
                        ),
                    )
                )
                await work.companies.save(
                    CompanyIdentity(
                        id=alias_id,
                        official_name="Fiction Labs LLC",
                        domains=(
                            CompanyDomain(
                                hostname="example.org",
                                status=ResolutionStatus.CONFIRMED,
                                evidence=(bindings[1].reference(),),
                            ),
                        ),
                    )
                )
                await work.companies.save(other)
                await work.jobs.save(vacancy)
                await work.evidence.append(route_proof)
                await work.routes.save(
                    RecruitmentRoute(
                        id=route_id,
                        company_id=company_id,
                        job_id=vacancy.id,
                        url=application,
                        route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
                        evidence=(route_proof.reference(),),
                    )
                )
                await work.documents.create(
                    DocumentAsset(
                        id=document_id,
                        owner_id=OWNER,
                        bucket="fixture-private",
                        object_key=f"{OWNER}/{document_id}",
                        media_type="text/plain",
                        size_bytes=len(body),
                        content_hash=sha256(body).hexdigest(),
                        created_at=now,
                    )
                )
                await work.commit()
            async with (
                api.router.lifespan_context(api),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=api),
                    base_url="http://fixture",
                    headers={"Authorization": f"Bearer {operator}"},
                ) as client,
            ):

                async def execute(path: str, data: object = None) -> UUID:
                    response = await client.post(
                        path, json=data, headers={"Idempotency-Key": uuid4().hex}
                    )
                    assert response.status_code == 202, response.text
                    identifier = UUID(response.json()["run_id"])
                    claim = await worker.claim()
                    assert claim and claim.run.id == identifier
                    await worker.execute_claim(claim)
                    finished = await worker.get_status(OWNER, identifier)
                    assert finished.state in {State.COMPLETED, State.PARTIAL}
                    assert (
                        finished.tasks[0].result
                        and finished.tasks[0].result.index_batch is None
                    )
                    return identifier

                run = await execute(
                    "/v1/knowledge/index", {"document_id": str(document_id)}
                )
                ready = await client.get(f"/v1/knowledge/indexing/{run}")
                assert ready.json()["percent"] == 100
                for mode in ("lexical", "semantic", "hybrid"):
                    response = await client.post(
                        "/v1/knowledge/retrieve",
                        json={
                            "query": "security operations",
                            "mode": mode,
                        },
                    )
                    assert response.status_code == 200, response.text
                    assert response.json()[0]["document_id"] == str(document_id)
                cached_id = await execute(
                    "/v1/knowledge/index", {"document_id": str(document_id)}
                )
                cached = await client.get(f"/v1/research/runs/{cached_id}/result")
                assert cached.json()["limitations"] == [
                    "Reused chunks from the earlier indexing run."
                ]
                await execute(
                    "/v1/knowledge/index",
                    {"document_id": str(document_id), "force": True},
                )
                none = await client.post(
                    "/v1/knowledge/retrieve", json={"query": "volcanic ash"}
                )
                assert none.json() == []
                assert not await worker.hiring.retrieve(
                    uuid4(), "security operations", "hybrid"
                )
                async with db.workflow_transaction() as repo:
                    assert not await repo.rows("select id from hiring.knowledge_chunks")

                resolution = await execute(
                    "/v1/entities/resolve",
                    {
                        "kind": "company",
                        "subject_id": str(company_id),
                        "candidate_id": str(other.id),
                    },
                )
                view = await client.get(f"/v1/entities/{company_id}/resolution")
                assert view.json()["matches"][0]["decision"] == "suggested"
                event = await client.post(
                    "/v1/entities/reviews",
                    headers={"Idempotency-Key": uuid4().hex},
                    json={
                        "run_id": str(resolution),
                        "candidate_id": str(other.id),
                        "action": "reject",
                        "reason": "Synthetic match lacks binding evidence.",
                    },
                )
                assert event.status_code == 200, event.text
                reversal = await client.post(
                    "/v1/entities/reviews",
                    headers={"Idempotency-Key": uuid4().hex},
                    json={
                        "run_id": str(resolution),
                        "candidate_id": str(other.id),
                        "action": "reverse",
                        "previous_id": event.json()["id"],
                        "reason": "Review reopened.",
                    },
                )
                assert (
                    reversal.status_code == 200
                    and reversal.json()["reverses"] == event.json()["id"]
                )

                alias_run = await execute(
                    "/v1/entities/resolve",
                    {
                        "kind": "company",
                        "subject_id": str(company_id),
                        "candidate_id": str(alias_id),
                    },
                )
                approval = await client.post(
                    "/v1/entities/reviews",
                    headers={"Idempotency-Key": uuid4().hex},
                    json={
                        "run_id": str(alias_run),
                        "candidate_id": str(alias_id),
                        "action": "confirm",
                        "reason": "Exact official domain association.",
                    },
                )
                assert approval.status_code == 200, approval.text
                current = await client.get(f"/v1/entities/{company_id}/resolution")
                assert current.json()["canonical_entity_id"] == str(alias_id)
                undone = await client.post(
                    "/v1/entities/reviews",
                    headers={"Idempotency-Key": uuid4().hex},
                    json={
                        "run_id": str(alias_run),
                        "candidate_id": str(alias_id),
                        "action": "reverse",
                        "previous_id": approval.json()["id"],
                        "reason": "Review restored both independent records.",
                    },
                )
                assert undone.status_code == 200, undone.text
                current = await client.get(f"/v1/entities/{company_id}/resolution")
                assert current.json()["canonical_entity_id"] is None

                await execute(f"/v1/companies/{company_id}/intelligence")
                detail = await client.get(f"/v1/companies/{company_id}/intelligence")
                assert detail.json()["company_profile"]["official_domains"] == [
                    "example.org"
                ]
                await execute(f"/v1/jobs/{vacancy.id}/responsibility")
                roles = await client.get(f"/v1/jobs/{vacancy.id}/responsibility")
                assert (
                    roles.json()["responsibilities"][0]["role"]
                    == "official_application"
                )
                await execute(f"/v1/jobs/{vacancy.id}/relevance")
                scores = await client.get(f"/v1/jobs/{vacancy.id}/relevance")
                assert (
                    scores.json()["relevance"][0]["category"] == "application_fallback"
                )
                combined_id = await execute(f"/v1/jobs/{vacancy.id}/intelligence")
                combined = await client.get(f"/v1/research/runs/{combined_id}/result")
                assert (
                    combined.json()["classification"]["department"] == "cybersecurity"
                )
                assert (
                    combined.json()["relevance"][0]["category"]
                    == "application_fallback"
                )
                async with db.workflow_transaction() as repo:
                    await repo.rows(
                        "select set_config('hiring.knowledge_owner', :owner, true)",
                        owner=str(OWNER),
                    )
                    await repo.rows(
                        "update hiring.knowledge_chunks "
                        "set indexed_at=now() - interval '31 days' "
                        "where owner_id=:owner and document_id=:doc",
                        owner=OWNER,
                        doc=document_id,
                    )
                assert not await worker.hiring.retrieve(
                    OWNER, "security operations", "hybrid"
                )
                await execute("/v1/knowledge/index", {"document_id": str(document_id)})
                assert await worker.hiring.retrieve(
                    OWNER, "security operations", "hybrid"
                )
                async with db.unit_of_work() as work:
                    await work.documents.remove(document_id, OWNER)
                    await work.commit()
                assert not await worker.hiring.retrieve(
                    OWNER, "security operations", "hybrid"
                )
        finally:
            await db.close()

    asyncio.run(exercise(), loop_factory=database_loop)
