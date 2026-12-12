"""Verify job analysis retry fencing and atomic publication."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from apps import workflow_service
from apps.config import load_settings
from apps.job_api import OWNER
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from database.job_intelligence import persist_report
from sdk.core.errors import ProviderUnavailableError
from sdk.core.models.jobs import JobReference
from sdk.jobs.report import AnalysisInput, JobIntelligenceReport
from sdk.workflows.models import State, TaskResult

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="run the disposable PostgreSQL suite")


def test_job_retry_stale_lease_and_report_rollback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_settings(
        env_file=None,
        environ={
            "APP_ENV": "development",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
            "WORKER_ENABLED": "true",
            "FEATURE_JOB_ANALYSIS": "true",
            "WORKER_POLL_INTERVAL_SECONDS": "0.1",
            "WORKER_HEARTBEAT_SECONDS": "0.2",
            "WORKER_LEASE_SECONDS": "2",
        },
    )

    async def exercise() -> None:
        at = datetime.now(UTC) + timedelta(seconds=30)
        db = Database(settings)
        service = WorkflowService(db, settings, clock=lambda: at)
        try:
            payload = AnalysisInput(
                description="Title: Rollback fixture " + uuid4().hex
            )
            run = await service.submit(OWNER, payload, uuid4().hex)
            first = await service.claim()
            assert first and first.run.id == run.id
            assert await service.finish(first, None, ProviderUnavailableError().detail)
            assert (
                await service.get_status(OWNER, run.id)
            ).state == State.RETRY_PENDING
            at += timedelta(seconds=8)
            await service.maintain()
            second = await service.claim()
            assert second and second.run.id == run.id and second.task.attempts == 2
            at += timedelta(seconds=3)
            await service.maintain()
            assert not await service.finish(second, TaskResult(), None)
            at += timedelta(seconds=16)
            await service.maintain()
            current = await service.claim()
            assert current and current.run.id == run.id and current.task.attempts == 3
            report = await service.job_pipeline.analyze(payload, run.id)
            assert report.job

            async def fail_after_write(
                session: AsyncSession,
                value: JobIntelligenceReport,
            ) -> JobIntelligenceReport:
                await persist_report(session, value)
                raise RuntimeError("synthetic publication failure")

            with monkeypatch.context() as patch:
                patch.setattr(workflow_service, "persist_report", fail_after_write)
                with pytest.raises(RuntimeError, match="synthetic publication failure"):
                    await service.finish(current, TaskResult(analysis=report), None)
            assert (await service.get_status(OWNER, run.id)).state == State.RUNNING
            async with db.unit_of_work() as work:
                assert await work.jobs.find(JobReference(job_id=report.job.id)) is None
                assert await work.evidence.get(report.evidence[0].id) is None
            assert await service.finish(current, TaskResult(analysis=report), None)
            assert (await service.get_status(OWNER, run.id)).state == State.PARTIAL
        finally:
            await db.close()

    asyncio.run(exercise(), loop_factory=database_loop)
