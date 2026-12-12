"""Disposable PostgreSQL with a real asyncio worker."""

import asyncio
import os
import socket
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from uuid import uuid4

import httpx
import pytest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)

from apps.api.main import create_app
from apps.config import load_settings
from apps.worker.__main__ import run_worker
from apps.workflow_api import OWNER
from apps.workflow_service import WorkflowConflict, WorkflowService
from database.connection import Database, database_loop
from sdk.core import ExecutionContext
from sdk.core.errors import (
    ProviderUnavailableError,
    ResourceNotFoundError,
    WorkflowError,
)
from sdk.workflows.models import (
    DiagnosticInput,
    State,
    TaskRequest,
    TaskResult,
    WorkflowRun,
    evolve,
    transition,
)
from sdk.workflows.registry import DIAGNOSTIC, REGISTRY, RegisteredTask, Registry

PORT = os.getenv("M04_TEST_PORT")
pytestmark = pytest.mark.skipif(not PORT, reason="run scripts/test_m04_database.py")


def test_workflows_with_live_worker(tmp_path: Path) -> None:
    assert PORT and PORT.isdigit()
    values = {
        "APP_ENV": "development",
        "DB_CONNECTION_MODE": "local",
        "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
        "WORKER_ENABLED": "true",
        "WORKER_POLL_INTERVAL_SECONDS": "0.2",
        "WORKER_HEARTBEAT_SECONDS": "0.5",
        "WORKER_LEASE_SECONDS": "2",
        "WORKFLOW_TIMEOUT_SECONDS": "90",
        "TASK_RETRY_BASE_DELAY_SECONDS": "0",
    }
    observations: list[tuple[str, bytes]] = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            size = int(self.headers["Content-Length"])
            assert self.path == "/v1/traces" and size <= 1_000_000
            batch = ExportTraceServiceRequest.FromString(self.rfile.read(size))
            observations.extend(
                (span.name, span.trace_id)
                for resource in batch.resource_spans
                for scope in resource.scope_spans
                for span in scope.spans
            )
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", 0), Collector) as collector:
        thread = Thread(target=collector.serve_forever, daemon=True)
        thread.start()
        try:
            port = collector.server_address[1]
            values.update(
                TRACING_ENABLED="true",
                OTEL_TRACE_SAMPLE_RATE="1",
                OTEL_EXPORTER_OTLP_ENDPOINT=f"http://127.0.0.1:{port}",
            )
            asyncio.run(
                exercise(tmp_path, values, observations), loop_factory=database_loop
            )
        finally:
            collector.shutdown()
            thread.join(timeout=5)


async def exercise(
    tmp_path: Path,
    values: dict[str, str],
    observations: list[tuple[str, bytes]],
) -> None:
    settings = load_settings(env_file=None, environ=values)
    database = Database(settings)
    service = WorkflowService(database, settings)
    owner = OWNER
    children: list[subprocess.Popen[bytes]] = []
    now = datetime.now(UTC)

    def clock() -> datetime:
        return now

    isolated = WorkflowService(database, settings, clock=clock)
    try:
        await exercise_faults(database, values)
        now = datetime.now(UTC) + timedelta(seconds=16)
        token = "fixture-http-operator-token-0000000"
        api = create_app(
            load_settings(
                env_file=None, environ=values | {"WORKFLOW_ADMIN_TOKEN": token}
            )
        )
        async with api.router.lifespan_context(api):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api),
                base_url="http://local-test",
            ) as client:
                response = await client.post(
                    "/v1/workflows/diagnostic",
                    json={"sample": 7},
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Idempotency-Key": "fixture",
                    },
                )
                assert response.status_code == 202
                run = WorkflowRun.model_validate(response.json())
        assert (
            await service.submit(owner, DiagnosticInput(sample=7), "fixture")
        ).id == run.id
        with pytest.raises(WorkflowConflict):
            await service.submit(owner, DiagnosticInput(sample=8), "fixture")
        with pytest.raises(ResourceNotFoundError):
            await service.cancel(uuid4(), run.id)
        cancelled = await service.submit(
            owner, DiagnosticInput(sample=2), "will-cancel"
        )
        assert (await service.cancel(owner, cancelled.id)).state == State.CANCELLED

        recovery = await isolated.submit(
            owner, DiagnosticInput(sample=0), "lost-worker"
        )
        ticket = recovery.tasks[0].ticket
        assert ticket
        message = TaskRequest(run_id=recovery.id, step_id="validate", ticket=ticket)
        claim, other = await asyncio.gather(
            isolated.claim(message), isolated.claim(message)
        )
        acquired = claim or other
        assert acquired and (claim is None) != (other is None)
        requested = await isolated.cancel(owner, recovery.id)
        assert requested.state == State.CANCELLATION_REQUESTED
        now += timedelta(seconds=3)
        await isolated.maintain()
        assert not await isolated.finish(acquired, TaskResult(value=0), None)
        assert (await isolated.get_status(owner, recovery.id)).state == State.CANCELLED
        assert any(
            e.event_type == "execution.recovered"
            for e in await isolated.get_history(owner, recovery.id)
        )

        # Separate worker process exposes its own Prometheus registry.
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            metrics_port = listener.getsockname()[1]

        with (tmp_path / "worker.log").open("wb") as log:
            children.append(
                subprocess.Popen(
                    [sys.executable, "-m", "apps.worker"],
                    cwd=tmp_path,
                    env=os.environ.copy()
                    | values
                    | {"METRICS_WORKER_PORT": str(metrics_port)},
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            )
        async with asyncio.timeout(65):
            while True:
                persisted = await service.get_status(owner, run.id)
                if persisted.state == State.COMPLETED:
                    break
                if any(process.poll() is not None for process in children):
                    pytest.fail((tmp_path / "worker.log").read_text())
                await asyncio.sleep(0.5)
        assert persisted.tasks[-1].result == TaskResult(value=22)
        async with asyncio.timeout(15):
            while True:
                api_traces = {
                    trace_id
                    for name, trace_id in observations
                    if name == "POST /v1/workflows/diagnostic"
                }
                worker_traces = {
                    trace_id
                    for name, trace_id in observations
                    if name == "workflow.task.execute"
                }
                if api_traces & worker_traces:
                    break
                await asyncio.sleep(0.2)
        async with httpx.AsyncClient() as metrics_client:
            response = await metrics_client.get(
                f"http://127.0.0.1:{metrics_port}/metrics"
            )
        assert response.status_code == 200 and "task_executions_total" in response.text
        assert str(run.id) not in response.text
        async with database.workflow_transaction() as repo:
            rows = await repo.rows(
                "select count(*) as count from hiring.audit_events "
                "where target_ref=:id",
                id=str(run.id),
            )
            assert rows[0]["count"] >= 1
        assert persisted.usage.requests_consumed == 4
        assert (await service.get_progress(owner, run.id)).percent == 100
        history = await service.get_history(owner, run.id)
        assert any(event.event_type == "task.queued" for event in history)
        assert sum(event.event_type == "task.started" for event in history) == 4
        with pytest.raises(WorkflowError):
            transition(persisted, State.RUNNING, datetime.now(UTC))
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=10)
        await database.close()


async def exercise_faults(database: Database, values: dict[str, str]) -> None:
    at = datetime.now(UTC)

    def clock() -> datetime:
        return at

    async def unavailable(
        data: DiagnosticInput, parents: tuple[TaskResult, ...], ctx: ExecutionContext
    ) -> TaskResult:
        raise ProviderUnavailableError()

    registry = Registry(
        tuple(
            RegisteredTask(REGISTRY.get(step.task).definition, unavailable)
            if step.task == "validate"
            else REGISTRY.get(step.task)
            for step in DIAGNOSTIC.steps
        )
    )
    owner = uuid4()
    settings = load_settings(env_file=None, environ=values | {"TASK_MAX_ATTEMPTS": "2"})
    service = WorkflowService(database, settings, registry=registry, clock=clock)
    run = await service.submit(owner, DiagnosticInput(), "fault-test")

    async with database.workflow_transaction() as repo:
        assert (await repo.diagnostics(at))["queue_depth"] == 1
    first_claim = await service.claim()
    assert first_claim is not None
    await service.execute_claim(first_claim)
    transient = await service.get_status(owner, run.id)
    assert transient.state == State.RETRY_PENDING
    assert await service.claim() is None
    at += timedelta(seconds=5)
    await service.maintain()
    retry_claim = await service.claim()
    assert retry_claim is not None
    await service.execute_claim(retry_claim)
    terminal = await service.get_status(owner, run.id)
    assert terminal.state == State.FAILED
    assert terminal.attempts == terminal.usage.requests_consumed == 2
    async with database.workflow_transaction() as repo:
        failures = await repo.failures(owner)
        assert len(failures) == 1 and failures[0]["retry_eligible"] is True
    replay = await service.retry(owner, run.id)
    assert replay.parent_id == run.id
    assert (await service.retry(owner, run.id)).id == replay.id
    await service.cancel(owner, replay.id)

    limited = WorkflowService(
        database,
        load_settings(
            env_file=None,
            environ=values | {"RESEARCH_MAX_REQUESTS": "1"},
        ),
        clock=clock,
    )
    bounded = await limited.submit(owner, DiagnosticInput(), "one-request")
    ticket = bounded.tasks[0].ticket
    assert ticket is not None
    first = TaskRequest(run_id=bounded.id, step_id="validate", ticket=ticket)
    await limited.execute(first)
    await limited.execute(first)
    assert await limited.claim() is None  # next step exceeds the remaining budget
    exhausted = await limited.get_status(owner, bounded.id)
    assert exhausted.state == State.PARTIAL
    assert exhausted.attempts == exhausted.usage.requests_consumed == 1
    assert any(
        event.event_type == "execution.budget_exhausted"
        for event in await limited.get_history(owner, bounded.id)
    )

    normal = WorkflowService(database, database.settings, clock=clock)
    abandoned = await normal.submit(owner, DiagnosticInput(), "abandoned-retry")
    old = await normal.claim()
    assert old is not None and old.run.id == abandoned.id
    at += timedelta(seconds=3)
    await normal.maintain()
    assert (await normal.get_status(owner, abandoned.id)).state == State.RETRY_PENDING
    at += timedelta(seconds=5)
    await normal.maintain()
    renewed = await normal.claim()
    assert renewed is not None and renewed.run.id == abandoned.id
    assert renewed.task.lease_id != old.task.lease_id and renewed.task.attempts == 2
    assert not await normal.finish(old, TaskResult(value=0), None)
    assert (
        await normal.cancel(owner, abandoned.id)
    ).state == State.CANCELLATION_REQUESTED
    assert await normal.finish(renewed, TaskResult(value=0), None)

    async def stall(
        data: DiagnosticInput, parents: tuple[TaskResult, ...], ctx: ExecutionContext
    ) -> TaskResult:
        await asyncio.sleep(2)
        return TaskResult(value=0)

    slow = Registry(
        tuple(
            RegisteredTask(
                evolve(REGISTRY.get(step.task).definition, timeout_seconds=1), stall
            )
            if step.task == "validate"
            else REGISTRY.get(step.task)
            for step in DIAGNOSTIC.steps
        )
    )
    timeout_service = WorkflowService(
        database,
        load_settings(
            env_file=None,
            environ=values | {"TASK_MAX_ATTEMPTS": "1"},
        ),
        registry=slow,
        clock=clock,
    )
    timeout_run = await timeout_service.submit(owner, DiagnosticInput(), "timeout-task")
    timeout_claim = await timeout_service.claim()
    assert timeout_claim is not None and timeout_claim.run.id == timeout_run.id
    await timeout_service.execute_claim(timeout_claim)
    assert (
        await timeout_service.get_status(owner, timeout_run.id)
    ).state == State.FAILED
    assert any(
        event.event_type == "task.timed_out"
        for event in await timeout_service.get_history(owner, timeout_run.id)
    )


def test_priority_rollback_and_graceful_drain() -> None:
    assert PORT and PORT.isdigit()
    settings = load_settings(
        env_file=None,
        environ={
            "APP_ENV": "development",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": f"postgresql://m04_fixture:m04-runtime-fixture@127.0.0.1:{PORT}/postgres",
            "WORKER_ENABLED": "true",
            "WORKER_CONCURRENCY": "1",
            "WORKER_POLL_INTERVAL_SECONDS": "0.1",
            "WORKER_HEARTBEAT_SECONDS": "0.2",
            "WORKER_LEASE_SECONDS": "2",
        },
    )

    async def check() -> None:
        database = Database(settings)
        owner = uuid4()
        stop = asyncio.Event()
        started = asyncio.Event()
        release = asyncio.Event()

        async def wait_to_finish(
            data: DiagnosticInput,
            parents: tuple[TaskResult, ...],
            ctx: ExecutionContext,
        ) -> TaskResult:
            started.set()
            await release.wait()
            return TaskResult(value=0)

        registry = Registry(
            tuple(
                RegisteredTask(REGISTRY.get(step.task).definition, wait_to_finish)
                if step.task == "validate"
                else REGISTRY.get(step.task)
                for step in DIAGNOSTIC.steps
            )
        )
        service = WorkflowService(database, settings, registry=registry)
        try:
            low = await service.submit(owner, DiagnosticInput(), "low", priority=-1)
            high = await service.submit(owner, DiagnosticInput(), "high", priority=1)
            future = await service.submit(
                owner,
                DiagnosticInput(),
                "future",
                priority=10,
                scheduled_at=datetime.now(UTC) + timedelta(minutes=1),
            )
            async with database.workflow_transaction() as repo:
                item = await repo.next_task(datetime.now(UTC), True, None)
                assert item and item.run_id == high.id
                async with database.workflow_transaction() as other:
                    second = await other.next_task(datetime.now(UTC), True, None)
                    assert second and second.run_id == low.id
            with pytest.raises(RuntimeError, match="roll back"):
                async with database.workflow_transaction() as repo:
                    item = await repo.next_task(datetime.now(UTC), True, None)
                    assert item and item.run_id == high.id
                    await repo.retire_ticket(item.ticket)
                    raise RuntimeError("roll back")
            async with asyncio.TaskGroup() as group:
                worker = group.create_task(run_worker(service, stop))
                try:
                    await asyncio.wait_for(started.wait(), timeout=5)
                    assert (
                        await service.get_status(owner, high.id)
                    ).state == State.RUNNING
                    assert (
                        await service.get_status(owner, low.id)
                    ).state == State.QUEUED
                    stop.set()
                    assert not worker.done()
                finally:
                    stop.set()
                    release.set()
            assert (await service.get_progress(owner, high.id)).completed == 1
            assert (await service.get_progress(owner, future.id)).completed == 0
            for run in (low, high, future):
                await service.cancel(owner, run.id)
        finally:
            await database.close()

    asyncio.run(check(), loop_factory=database_loop)
