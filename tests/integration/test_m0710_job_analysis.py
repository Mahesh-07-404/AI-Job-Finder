"""Job analysis through the actual API, queue, worker, and M04 repositories."""

import asyncio
import os
from uuid import uuid4

import httpx
import pytest

from apps.api.main import create_app
from apps.config import load_settings
from apps.job_api import OWNER
from apps.worker.__main__ import run_worker
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from engines.job_intelligence import pipeline
from sdk.jobs.report import AnalysisInput, JobIntelligenceReport
from sdk.workflows.models import State

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="run the disposable PostgreSQL suite")


def test_analysis_worker_api_dedup_and_evidence() -> None:
    token = "synthetic-single-user-operator-token-0000"
    env = {
        "APP_ENV": "development",
        "DB_CONNECTION_MODE": "local",
        "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
        "WORKER_ENABLED": "true",
        "WORKFLOW_ADMIN_TOKEN": token,
        "FEATURE_JOB_ANALYSIS": "true",
        "FEATURE_COMPANY_RESOLUTION": "true",
        "WORKER_POLL_INTERVAL_SECONDS": "0.1",
    }
    settings = load_settings(environ=env, env_file=None)

    async def exercise() -> None:
        database = Database(settings)
        service = WorkflowService(database, settings)
        app = create_app(settings)
        stop = asyncio.Event()
        random_key = uuid4().hex
        headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": random_key}
        description = (
            "Title: Jr. Backend Dev\nCompany: Fictional Labs\nSkills: JS, Postgres"
        )
        try:
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://local-test"
                ) as client:
                    intake = "/v1/jobs/analyze"
                    assert (
                        await client.post(intake, json={"description": description})
                    ).status_code == 401
                    first = await client.post(
                        intake, headers=headers, json={"description": description}
                    )
                    assert first.status_code == 202
                    run_id = first.json()["run_id"]
                    repeated = await client.post(
                        intake, headers=headers, json={"description": description}
                    )
                    assert repeated.json()["run_id"] == run_id
                    conflict = await client.post(
                        intake,
                        headers=headers,
                        json={"description": "Title: Other job"},
                    )
                    assert conflict.status_code == 409
                    queued = await service.submit(
                        OWNER,
                        AnalysisInput(description="Title: Cancelled"),
                        uuid4().hex,
                    )
                    assert (
                        await service.cancel(OWNER, queued.id)
                    ).state == State.CANCELLED
                    async with asyncio.TaskGroup() as group:
                        group.create_task(run_worker(service, stop))
                        try:

                            async def await_report(
                                identifier: str,
                            ) -> JobIntelligenceReport:
                                path = f"/v1/jobs/analysis/{identifier}/result"
                                async with asyncio.timeout(12):
                                    while True:
                                        response = await client.get(
                                            path, headers=headers
                                        )
                                        if response.status_code == 200:
                                            return JobIntelligenceReport.model_validate(
                                                response.json()
                                            )
                                        assert response.status_code == 409
                                        await asyncio.sleep(0.1)

                            report = await await_report(run_id)
                            assert (
                                report.job
                                and report.job.title == "Junior Backend Developer"
                            )
                            assert (
                                report.status == "partial"
                                and report.company.state == "unverified"
                            )
                            assert len(report.job.evidence) >= 3
                            assert all(
                                record.status == "unknown" for record in report.evidence
                            )
                            record = await client.get(
                                f"/v1/jobs/{report.job.id}", headers=headers
                            )
                            assert record.status_code == 200
                            assert record.json()["requirements"]["skills"] == [
                                "JavaScript",
                                "PostgreSQL",
                            ]
                            progress = await client.get(
                                f"/v1/jobs/analysis/{run_id}", headers=headers
                            )
                            assert progress.json()["percent"] == 100
                            next_run = await client.post(
                                intake,
                                headers=headers | {"Idempotency-Key": uuid4().hex},
                                json={"description": description},
                            )
                            next_report = await await_report(next_run.json()["run_id"])
                            assert (
                                next_report.job and next_report.job.id == report.job.id
                            )
                            assert (
                                next_report.job.first_observed_at
                                == report.job.first_observed_at
                            )
                            related = await client.post(
                                intake,
                                headers=headers | {"Idempotency-Key": uuid4().hex},
                                json={
                                    "description": description,
                                    "url": "https://example.org/jobs/" + uuid4().hex,
                                },
                            )
                            similar = await await_report(related.json()["run_id"])
                            assert similar.job and similar.job.id != report.job.id
                            assert report.job.id in similar.possible_duplicate_ids
                            async with database.unit_of_work() as work:
                                assert len(await work.jobs.versions(report.job.id)) == 2
                                for ref in next_report.job.evidence:
                                    assert (
                                        await work.evidence.get(ref.record_id)
                                        is not None
                                    )
                        finally:
                            stop.set()
        finally:
            await database.close()

    asyncio.run(exercise(), loop_factory=database_loop)


def test_first_party_employer_and_careers_persist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def official(url: str, **_limits: object) -> tuple[str, str]:
        return (
            '<a href="/careers">Careers</a><script type="application/ld+json">'
            '{"@type":"JobPosting","title":"Research Engineer",'
            '"description":"Build tools",'
            '"hiringOrganization":{"name":"Fiction Labs","sameAs":"https://example.org/"},'
            '"applicationUrl":"https://example.org/apply"}'
            "</script>",
            url,
        )

    monkeypatch.setattr(pipeline, "retrieve_official", official)
    settings = load_settings(
        env_file=None,
        environ={
            "APP_ENV": "development",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
            "WORKER_ENABLED": "true",
            "FEATURE_JOB_ANALYSIS": "true",
            "FEATURE_COMPANY_RESOLUTION": "true",
            "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
            "JOB_APPROVED_CAREERS_HOSTS": '["example.org"]',
        },
    )

    async def exercise() -> None:
        db = Database(settings)
        service = WorkflowService(db, settings)
        try:
            request = AnalysisInput.model_validate(
                {"url": "https://example.org/jobs/" + uuid4().hex}
            )
            run = await service.submit(OWNER, request, uuid4().hex)
            claim = await service.claim()
            assert claim and claim.run.id == run.id
            await service.execute_claim(claim)
            finished = await service.get_status(OWNER, run.id)
            assert finished.state == State.COMPLETED
            value = finished.tasks[0].result
            assert value and value.analysis and value.analysis.company.employer
            company = value.analysis.company.employer
            assert value.analysis.job and value.analysis.job.company_id == company.id
            assert str(company.careers_url) == "https://example.org/careers"
            async with db.unit_of_work() as work:
                assert await work.companies.get(company.id) == company
                await work.evidence.require_evidence(
                    company.evidence[0], supported=True
                )
        finally:
            await db.close()

    asyncio.run(exercise(), loop_factory=database_loop)
