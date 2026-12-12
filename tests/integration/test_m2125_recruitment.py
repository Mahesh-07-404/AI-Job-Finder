"""Disposable API-to-worker publication, graph and ownership transaction."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import HttpUrl

from apps import auth
from apps.api.main import create_app
from apps.config import Settings, load_settings
from apps.config_sections import VerificationSettings
from apps.research_api import OWNER
from apps.workflow_service import WorkflowService
from database.career import CareerRecords
from database.connection import Database, database_loop
from providers.jobs import greenhouse_board
from providers.research import public_contacts
from providers.research.mail_validation import DNSMailRouting, ZeroBounceMailboxProvider
from sdk.contacts.technical import Routing
from sdk.core.context import ExecutionContext
from sdk.core.enums import (
    ClaimCategory,
    DeliverabilityStatus,
    EvidenceStatus,
    RecruitmentRouteType,
    ResolutionStatus,
    SourcePermission,
    SourceType,
)
from sdk.core.interfaces import DocumentUpload
from sdk.core.models.companies import CompanyDomain, CompanyIdentity, Department
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.core.models.jobs import JobPosting, JobReference, JobRequirements
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.core.models.verification import DeliverabilityAssessment
from sdk.jobs.source_sync import source_id
from sdk.research.models import ResearchInput
from sdk.storage.adapters.supabase import SupabaseStorage
from sdk.storage.models import DocumentAsset
from sdk.workflows.models import State

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="run disposable PostgreSQL suite")


def test_approved_publication_produces_evidence_graph_and_rank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "synthetic-recruitment-operator-token-4444"
    settings = load_settings(
        env_file=None,
        environ={
            "APP_ENV": "development",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
            "WORKER_ENABLED": "true",
            "WORKFLOW_ADMIN_TOKEN": token,
            "FEATURE_HIRING_GRAPH": "true",
            "FEATURE_RECRUITMENT_RANKING": "true",
            "FEATURE_CONTACT_PROVIDERS": "true",
            "FEATURE_PUBLISHED_CONTACT_DISCOVERY": "true",
            "FEATURE_CONTACT_OWNERSHIP": "true",
            "FEATURE_EMAIL_VALIDATION": "true",
            "FEATURE_CONTACT_REPORTING": "true",
            "FEATURE_AGENT_DIAGNOSTIC": "true",
            "FEATURE_AGENT_RESEARCH": "true",
            "FEATURE_JOB_DISCOVERY": "true",
            "FEATURE_CANDIDATE_INTELLIGENCE": "true",
            "FEATURE_DOCUMENT_PROCESSING": "true",
            "STORAGE_ENABLED": "true",
            "SUPABASE_URL": "https://fixture.example.org",
            "SUPABASE_SECRET_KEY": "synthetic-storage-fixture-only",
            "SUPABASE_STORAGE_BUCKET": "fixture",
            "FEATURE_PROFILE_MATCHING": "true",
            "FEATURE_IN_APP_MONITORING": "true",
            "FEATURE_CAREER_DRAFTS": "true",
            "FEATURE_APPLICATION_TRACKING": "true",
            "CAREER_DISCOVERY_INTERVAL_MINUTES": "60",
            "FEATURE_JOB_SOURCE_SYNC": "true",
            "JOB_APPROVED_GREENHOUSE_BOARDS": '["fixture-board"]',
            "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
            "CONTACT_APPROVED_HOSTS": '["example.org"]',
        },
    )

    async def transport(url: str, **_limits: object) -> tuple[str, str]:
        assert url == "https://example.org/jobs/fixture"
        return (
            '<a href="mailto:recruitment@example.org">Email job applications</a>'
            '<a href="mailto:person@example.org">Email the recruitment team</a>'
            '<div hidden><a href="mailto:careers@example.org">Apply by email</a></div>'
            '<a href="mailto:jobs@example.org">Do not email applications</a>',
            url,
        )

    async def dns(_self: DNSMailRouting, domain: str) -> Routing:
        assert domain == "example.org"
        return "mx"

    async def mailbox(
        _self: ZeroBounceMailboxProvider, address: str
    ) -> DeliverabilityAssessment:
        assert address == "recruitment@example.org"
        return DeliverabilityAssessment(
            status=DeliverabilityStatus.VALID,
            provider_id="zerobounce",
            checked_at=datetime.now(UTC),
        )

    monkeypatch.setattr(ZeroBounceMailboxProvider, "assess", mailbox)

    async def listings(
        url: str, host: str, max_bytes: int, redirects: int, mime: str
    ) -> tuple[bytes, str]:
        assert url == "https://boards-api.greenhouse.io/v1/boards/fixture-board/jobs"
        assert host == "boards-api.greenhouse.io" and redirects == 0
        assert max_bytes > 0 and mime == "application/json"
        return (
            b'{"jobs":[{"id":987654,"internal_job_id":9,"title":"Fixture role",'
            b'"absolute_url":"https://boards.greenhouse.io/fixture-board/jobs/987654"}]}',
            url,
        )

    document_id = uuid4()
    resume_bytes = b"Skills: Rust, Python, person@example.org"

    async def read_resume(
        _self: SupabaseStorage,
        identifier: UUID,
        context: ExecutionContext,
    ) -> DocumentUpload:
        assert identifier == document_id and context.user_id == OWNER
        return DocumentUpload(
            document_id=identifier, media_type="text/plain", content=resume_bytes
        )

    monkeypatch.setattr(SupabaseStorage, "read", read_resume)
    monkeypatch.setattr(greenhouse_board, "_body", listings)
    monkeypatch.setattr(public_contacts, "retrieve_official", transport)
    monkeypatch.setattr(DNSMailRouting, "assess", dns)

    async def exercise() -> None:
        db = Database(settings)
        worker = WorkflowService(db, settings)
        api = create_app(settings)
        now = datetime.now(UTC)
        employer, vacancy = uuid4(), uuid4()
        vacancy_url = HttpUrl("https://example.org/jobs/fixture")
        record = EvidenceRecord(
            claim=EvidenceClaim(
                category=ClaimCategory.COMPANY_IDENTITY,
                subject_id=employer,
                statement=f"Fictional Labs hires for {vacancy_url}",
            ),
            source=EvidenceSource(
                url=vacancy_url,
                source_type=SourceType.OFFICIAL_SITE,
                retrieved_at=now,
                policy=SourcePolicy(permission=SourcePermission.PERMITTED),
            ),
            locator="json_ld:hiringOrganization",
            observed_at=now,
            status=EvidenceStatus.SUPPORTED,
        )
        department_proof = EvidenceRecord(
            claim=EvidenceClaim(
                category=ClaimCategory.COMPANY_IDENTITY,
                subject_id=employer,
                statement="Department: Security",
            ),
            source=record.source,
            locator="page:departments",
            observed_at=now,
            status=EvidenceStatus.SUPPORTED,
        )
        company = CompanyIdentity(
            id=employer,
            official_name="Fictional Labs",
            status=ResolutionStatus.CONFIRMED,
            evidence=(record.reference(),),
            departments=(
                Department(name="Security", evidence=(department_proof.reference(),)),
            ),
            domains=(
                CompanyDomain(
                    hostname="example.org",
                    status=ResolutionStatus.CONFIRMED,
                    evidence=(record.reference(),),
                ),
            ),
        )
        job = JobPosting(
            id=vacancy,
            title="Synthetic analyst",
            requirements=JobRequirements(skills=("Python", "SQL")),
            company_id=employer,
            canonical_url=vacancy_url,
            first_observed_at=now,
        )
        try:
            async with db.unit_of_work() as work:
                await work.evidence.append(record)
                await work.evidence.append(department_proof)
                await work.companies.save(company)
                await work.jobs.save(job)
                await work.documents.create(
                    DocumentAsset(
                        id=document_id,
                        owner_id=OWNER,
                        bucket="fixture",
                        object_key=f"{OWNER}/{document_id}",
                        media_type="text/plain",
                        size_bytes=len(resume_bytes),
                        content_hash=sha256(resume_bytes).hexdigest(),
                        created_at=now,
                    )
                )
                await work.commit()
            async with (
                api.router.lifespan_context(api),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=api),
                    base_url="http://fixture",
                    headers={"Authorization": f"Bearer {token}"},
                ) as client,
            ):

                async def run(
                    path: str,
                    expected: State = State.COMPLETED,
                    processor: WorkflowService = worker,
                ) -> UUID:
                    response = await client.post(
                        path, headers={"Idempotency-Key": uuid4().hex}
                    )
                    assert response.status_code == 202, response.text
                    run_id = UUID(response.json()["run_id"])
                    claim = await processor.claim()
                    assert claim and claim.run.id == run_id
                    await processor.execute_claim(claim)
                    finished = await processor.get_status(OWNER, run_id)
                    assert finished.state == expected and finished.tasks[0].result
                    assert not finished.tasks[0].result.publications
                    return run_id

                run_id = await run(f"/v1/jobs/{vacancy}/recruitment/intelligence")
                data = (await client.get(f"/v1/research/runs/{run_id}/result")).json()
                assert data["discovery_status"] == "found"
                assert "recruitment@example.org" not in str(data)
                assert data["ranking"]["routes"][0]["category"] == "direct_vacancy"
                assert len(data["contact_ownership"]) == 1
                route_id = data["ranking"]["routes"][0]["route_id"]
                ownership = (
                    await client.get(f"/v1/recruitment/routes/{route_id}/ownership")
                ).json()
                assert ownership["state"] == "authoritative"
                assert (
                    ownership["assessment"]["deliverability"]["status"] == "not_checked"
                )
                await run(f"/v1/recruitment/routes/{route_id}/ownership")
                results = (
                    await client.get(f"/v1/jobs/{vacancy}/recruitment/routes")
                ).json()
                assert [entry["route"]["email"] for entry in results] == [
                    "recruitment@example.org"
                ]
                proof = (
                    await client.get(f"/v1/recruitment/routes/{route_id}/evidence")
                ).json()
                assert proof[0]["locator"] == "html:mailto:1"
                graph = (
                    await client.get(
                        f"/v1/jobs/{vacancy}/hiring-graph", params={"depth": 1}
                    )
                ).json()
                assert {item["relation"] for item in graph["edges"]} == {
                    "belongs_to",
                    "vacancy_route",
                }
                expanded = (
                    await client.get(
                        f"/v1/jobs/{vacancy}/hiring-graph", params={"depth": 2}
                    )
                ).json()
                assert any(
                    item["relation"] == "company_department"
                    for item in expanded["edges"]
                )
                await run(f"/v1/recruitment/routes/{route_id}/validate", State.PARTIAL)
                history = (
                    await client.get(f"/v1/recruitment/routes/{route_id}/verification")
                ).json()
                assert history[0]["mail_routing"] == "mx"
                assert history[0]["deliverability"]["status"] == "not_checked"
                report_id = await run(f"/v1/jobs/{vacancy}/contact-intelligence")
                report = (await client.get(f"/v1/reports/{report_id}")).json()
                assert report["status"] == "not_found"
                assert report["recruitment_routes"] == []
                assert "recruitment@example.org" not in str(report)
                portal_id = uuid4()
                portal = HttpUrl("https://example.org/apply/fixture")
                portal_proof = EvidenceRecord(
                    claim=EvidenceClaim(
                        category=ClaimCategory.RECRUITMENT_ROUTE,
                        statement=f"Official application URL: {portal}",
                        subject_id=portal_id,
                        job_id=vacancy,
                    ),
                    source=record.source,
                    locator="html:application:1",
                    observed_at=now,
                    status=EvidenceStatus.SUPPORTED,
                )
                async with db.unit_of_work() as work:
                    await work.evidence.append(portal_proof)
                    await work.routes.save(
                        RecruitmentRoute(
                            id=portal_id,
                            company_id=employer,
                            job_id=vacancy,
                            route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
                            url=portal,
                            evidence=(portal_proof.reference(),),
                        )
                    )
                    await work.commit()
                fallback_id = await run(f"/v1/jobs/{vacancy}/contact-intelligence")
                fallback = (await client.get(f"/v1/reports/{fallback_id}")).json()
                assert fallback["official_application_fallback"] == str(portal)
                citations = (
                    await client.get(f"/v1/reports/{fallback_id}/evidence")
                ).json()
                assert [entry["id"] for entry in citations] == [str(portal_proof.id)]
                exported = await client.get(
                    f"/v1/reports/{report_id}/export?format=markdown"
                )
                assert exported.status_code == 200 and "not_found" in exported.text
                mailbox_settings = settings.model_copy(
                    update={
                        "verification": VerificationSettings(
                            enabled=True, provider="zerobounce"
                        ),
                    }
                )
                mailbox_worker = WorkflowService(db, mailbox_settings)
                await run(
                    f"/v1/recruitment/routes/{route_id}/validate",
                    processor=mailbox_worker,
                )
                await run(
                    f"/v1/recruitment/routes/{route_id}/validate",
                    processor=mailbox_worker,
                )
                verified_id = await run(f"/v1/jobs/{vacancy}/contact-intelligence")
                verified = (await client.get(f"/v1/reports/{verified_id}")).json()
                assert verified["status"] == "completed"
                assert (
                    verified["recruitment_routes"][0]["email"]
                    == "recruitment@example.org"
                )
                assert (
                    verified["verification"][0]["deliverability"]["status"] == "valid"
                )
                pending = await client.post(
                    "/v1/agents/diagnostic", headers={"Idempotency-Key": uuid4().hex}
                )
                assert pending.status_code == 202
                agent_id = UUID(pending.json()["run_id"])
                read = await worker.claim()
                assert read and read.run.id == agent_id and read.step.id == "read"
                await worker.execute_claim(read)
                saved = await worker.get_status(OWNER, agent_id)
                checkpoint = saved.tasks[0].result
                assert checkpoint and checkpoint.diagnostic_checkpoint
                assert checkpoint.diagnostic_checkpoint.state == "checkpointed"
                replacement = WorkflowService(db, settings)
                finish = await replacement.claim()
                assert (
                    finish and finish.run.id == agent_id and finish.step.id == "finish"
                )
                await replacement.execute_claim(finish)
                agent = (await client.get(f"/v1/agents/runs/{agent_id}")).json()
                assert agent["diagnostic"]["state"] == "complete"
                assert len(agent["diagnostic"]["citations"]) == 1
                assert (await client.get(f"/v1/reports/{agent_id}")).status_code == 404
                queued = await client.post(
                    f"/v1/jobs/{vacancy}/agent-research",
                    headers={"Idempotency-Key": uuid4().hex},
                )
                assert queued.status_code == 202
                supervised = UUID(queued.json()["run_id"])
                for step in ("plan", "collect", "review", "report"):
                    resumed = WorkflowService(db, settings)
                    claim = await resumed.claim()
                    assert (
                        claim and claim.run.id == supervised and claim.step.id == step
                    )
                    await resumed.execute_claim(claim)
                plan_response = await client.get(
                    f"/v1/agent-research/{supervised}/plan"
                )
                assert plan_response.json()["job_id"] == str(vacancy)
                completed = await client.get(f"/v1/agent-research/{supervised}/result")
                assert completed.status_code == 200
                supervised_result = completed.json()
                assert len(supervised_result["agent_reviews"]) == 2
                candidate_report = supervised_result["contact_report"]
                assert (
                    candidate_report["recruitment_routes"]
                    == verified["recruitment_routes"]
                )
                assert candidate_report["evidence"] == verified["evidence"]
                assert candidate_report["official_application_fallback"] == str(portal)
                assert plan_response.json()["mode"] == "deterministic"
                assert all(
                    item["accepted"] for item in completed.json()["agent_reviews"]
                )
                assert (
                    await client.get(f"/v1/reports/{supervised}")
                ).status_code == 200
                canceled = await client.post(
                    f"/v1/jobs/{vacancy}/agent-research",
                    headers={"Idempotency-Key": uuid4().hex},
                )
                canceled_id = canceled.json()["run_id"]
                state = await client.post(f"/v1/agent-research/{canceled_id}/cancel")
                assert state.json()["state"] == "cancelled"
                identifier = source_id("fixture-board")
                first_sync = await run(f"/v1/job-sources/{identifier}/sync")
                await run(f"/v1/job-sources/{identifier}/sync")
                sync_result = await client.get(
                    f"/v1/job-sources/runs/{first_sync}/result"
                )
                assert sync_result.json()["source_sync"]["retained"] == 1
                assert (
                    await client.post(
                        f"/v1/job-sources/{uuid4()}/sync",
                        headers={"Idempotency-Key": uuid4().hex},
                    )
                ).status_code == 404
                async with db.unit_of_work() as work:
                    posting = await work.jobs.find(
                        JobReference(
                            canonical_url=HttpUrl(
                                "https://boards.greenhouse.io/fixture-board/jobs/987654"
                            )
                        )
                    )
                    assert posting and posting.title == "Fixture role"
                    assert len(await work.jobs.versions(posting.id)) == 2
                profile_id = uuid4()
                prefix = f"/v1/career/profiles/{profile_id}"
                profile_data = {
                    "consent": True,
                    "in_app_notifications": True,
                    "scheduled_discovery": True,
                    "profile": {
                        "id": str(profile_id),
                        "skills": [{"name": "Python"}],
                        "preferences": {"titles": ["Fixture"]},
                    },
                }
                saved_profile = await client.put(prefix, json=profile_data)
                assert saved_profile.status_code == 200
                async with db.workflow_transaction() as repo:
                    await repo.rows(
                        "update hiring.workflow_schedules set next_at=now() "
                        "where id='maintenance'"
                    )
                await worker.maintain()
                automatic = await worker.claim()
                assert automatic and isinstance(automatic.run.input, ResearchInput)
                assert automatic.run.input.automated
                await worker.execute_claim(automatic)
                discovery_id = await run(f"{prefix}/discovery/{identifier}")
                await run(f"{prefix}/discovery/{identifier}")
                opportunity = await client.get(f"/v1/career/artifacts/{discovery_id}")
                assert len(opportunity.json()["result"]["opportunities"]) == 1
                notices = await client.get(f"{prefix}/notifications")
                assert len(notices.json()) == 1
                discovered_id = notices.json()[0]["job_id"]
                marked = await client.post(
                    f"{prefix}/notifications/{discovered_id}/read"
                )
                assert marked.status_code == 204
                assert (await client.get(f"{prefix}/notifications")).json()[0][
                    "read_at"
                ]
                resume_id = await run(f"{prefix}/resume/{document_id}")
                resume = await client.get(f"/v1/career/artifacts/{resume_id}")
                proposals = resume.json()["result"]["proposals"]
                assert [item["skill"] for item in proposals] == ["Rust", "Python"]
                assert all(item["locator"] for item in proposals)
                fresh_profile = await client.get(prefix)
                assert [
                    skill["name"] for skill in fresh_profile.json()["profile"]["skills"]
                ] == ["Python"]
                match_id = await run(f"{prefix}/matches/{vacancy}")
                matched = await client.get(f"/v1/career/artifacts/{match_id}")
                assert matched.json()["result"]["score"] == 50
                assert matched.json()["result"]["skill_gaps"] == ["SQL"]
                draft_id = await run(f"{prefix}/drafts/{vacancy}")
                drafted = await client.get(f"/v1/career/artifacts/{draft_id}")
                assert drafted.json()["result"]["supporting_candidate_facts"] == [
                    "Python"
                ]
                assert drafted.json()["result"]["recipient"] is None
                saved_app = await client.post(f"/v1/applications/jobs/{vacancy}")
                assert saved_app.status_code == 201
                app_id = saved_app.json()["id"]
                assert (await client.post(f"/v1/applications/jobs/{vacancy}")).json()[
                    "id"
                ] == app_id
                assert not (
                    await client.get(f"/v1/applications/{app_id}/follow-up")
                ).json()["available"]
                draft_path = f"/v1/drafts/{draft_id}"
                edited = await client.put(
                    draft_path,
                    json={
                        "expected_revision": 1,
                        "subject": "Updated interest",
                        "body": "Reviewed text",
                    },
                )
                assert (
                    edited.status_code == 200
                    and edited.json()["draft"]["revision"] == 2
                )
                stale = await client.put(
                    draft_path,
                    json={
                        "expected_revision": 1,
                        "body": "Stale text",
                    },
                )
                assert stale.status_code == 409
                versions = (
                    await client.get(f"{draft_path}/revisions?limit=1&offset=1")
                ).json()
                assert versions[0]["draft"]["revision"] == 1
                exported_draft = await client.get(f"{draft_path}/export")
                assert (
                    exported_draft.status_code == 200
                    and "Reviewed text" in exported_draft.text
                )
                archived = await client.post(
                    f"{draft_path}/archive?expected_revision=2"
                )
                assert archived.json()["archived"]
                restored = await client.post(
                    f"{draft_path}/archive?expected_revision=3&archived=false"
                )
                assert not restored.json()["archived"]
                regenerated = await client.post(
                    f"{draft_path}/regenerate?expected_revision=4"
                )
                assert (
                    regenerated.status_code == 200
                    and regenerated.json()["draft"]["revision"] == 5
                )
                assert regenerated.json()["draft"]["supporting_candidate_facts"] == [
                    "Python"
                ]
                assert (await client.get(f"/v1/applications/{app_id}")).json()[
                    "status"
                ] == "saved"
                applied = await client.post(
                    f"/v1/applications/{app_id}/status",
                    json={
                        "previous_status": "saved",
                        "status": "applied_manually",
                        "occurred_at": (
                            datetime.now(UTC) - timedelta(days=8)
                        ).isoformat(),
                    },
                )
                assert (
                    applied.status_code == 200
                    and applied.json()["status"] == "applied_manually"
                )
                assert (
                    len(
                        (await client.get(f"/v1/applications/{app_id}/timeline")).json()
                    )
                    == 1
                )
                followup = await client.post(
                    f"/v1/applications/{app_id}/follow-up/{profile_id}",
                    headers={"Idempotency-Key": uuid4().hex},
                )
                assert (
                    followup.status_code == 201 and followup.json()["recipient"] is None
                )
                assert followup.json()["draft_type"] == "follow_up"
                foreign_owner = uuid4()

                async def auth_fixture(
                    _settings: Settings,
                    token: str,
                    _client: httpx.AsyncClient,
                ) -> UUID | None:
                    return {"owner-fixture": OWNER, "other-fixture": foreign_owner}.get(
                        token
                    )

                monkeypatch.setattr(auth, "verify_user", auth_fixture)
                secure_settings = settings.model_copy(
                    update={
                        "supabase": settings.supabase.model_copy(
                            update={"auth_enabled": True}
                        ),
                    }
                )
                secured = create_app(secure_settings)
                secured.state.database = db
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=secured),
                    base_url="http://secured",
                ) as authenticated:
                    one = {"Authorization": "Bearer owner-fixture"}
                    two = {"Authorization": "Bearer other-fixture"}
                    assert (await authenticated.get("/v1/me")).status_code == 401
                    assert (await authenticated.get("/v1/me", headers=one)).json()[
                        "user_id"
                    ] == str(OWNER)
                    assert (
                        await authenticated.get(prefix, headers=one)
                    ).status_code == 200
                    assert (
                        await authenticated.get(prefix, headers=two)
                    ).status_code == 404
                    assert (
                        await authenticated.get(draft_path, headers=two)
                    ).status_code == 404
                    assert (
                        await authenticated.get(
                            f"/v1/applications/{app_id}", headers=two
                        )
                    ).status_code == 404
                    assert (
                        await authenticated.post(
                            f"/v1/applications/jobs/{vacancy}", headers=one
                        )
                    ).status_code == 404
                    public_application = await authenticated.post(
                        f"/v1/applications/jobs/{discovered_id}",
                        headers=two,
                    )
                    assert public_application.status_code == 201
                    assert public_application.json()["user_id"] == str(foreign_owner)
                async with db.workflow_transaction() as repo:
                    career = CareerRecords(repo)
                    await career.scope(uuid4())
                    assert await career.profile(profile_id) is None
                    assert await career.artifact(draft_id) is None
                assert (await client.delete(prefix)).status_code == 204
                assert (
                    await client.get(f"/v1/career/artifacts/{discovery_id}")
                ).status_code == 404
                assert (
                    await client.get(f"/v1/career/artifacts/{draft_id}")
                ).status_code == 404
                async with db.workflow_transaction() as repo:
                    assert not await repo.rows(
                        "select id from hiring.recruitment_graph_snapshots"
                    )
                    await repo.rows(
                        "select set_config('hiring.graph_owner', :id, true)",
                        id=str(OWNER),
                    )
                    assert await repo.rows(
                        "select source_id from hiring.recruitment_graph_edges"
                    )
                async with db.unit_of_work() as work:
                    assert (
                        len(await work.verification.list_for_route(UUID(route_id))) == 4
                    )
        finally:
            await db.close()

    asyncio.run(exercise(), loop_factory=database_loop)
