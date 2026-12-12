"""Independently executable asyncio worker for registered workflows."""

import asyncio
import signal

from apps import observability
from apps.config import load_settings
from apps.worker.metrics_server import WorkerMetricsServer
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from sdk.core.errors import RepositoryError
from sdk.observability.metrics import get_metrics
from sdk.observability.tracing import span


async def _pause(stop: asyncio.Event, interval: float) -> None:
    try:
        async with asyncio.timeout(interval):
            await stop.wait()
    except TimeoutError:
        pass


async def run_worker(service: WorkflowService, stop: asyncio.Event) -> None:
    """Stop claiming on shutdown and drain the bounded set of active handlers."""
    options = service.settings.workflow

    async def consume() -> None:
        while not stop.is_set():
            try:
                claim = await service.claim()
                if claim is None:
                    await _pause(stop, options.worker_poll_interval_seconds)
                else:
                    await service.execute_claim(claim)
            except RepositoryError:
                service.log.warning("worker.database_unavailable", status="retrying")
                await _pause(stop, options.worker_poll_interval_seconds)

    async def maintain() -> None:
        while not stop.is_set():
            try:
                with span("workflow.maintenance", component="worker"):
                    await service.maintain()
                get_metrics().worker_available(True)
            except RepositoryError:
                get_metrics().worker_available(False)
                service.log.warning("worker.maintenance_unavailable", status="retrying")
            await _pause(stop, options.worker_poll_interval_seconds)

    async with asyncio.TaskGroup() as group:
        group.create_task(maintain())
        for _ in range(options.worker_concurrency):
            group.create_task(consume())


async def _main() -> None:
    settings = load_settings()
    if not settings.workflow.worker_enabled:
        raise SystemExit("Set WORKER_ENABLED=true and configure DATABASE_URL.")
    config = observability.install(settings, "worker")
    database = Database(settings)
    metrics = WorkerMetricsServer(config)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    def request_stop(_signum: int, _frame: object) -> None:
        loop.call_soon_threadsafe(stop.set)

    previous = {
        sig: signal.signal(sig, request_stop) for sig in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        metrics.start()
        await run_worker(WorkflowService(database, settings), stop)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        metrics.stop()
        await database.close()
        observability.stop()


if __name__ == "__main__":
    asyncio.run(_main(), loop_factory=database_loop)
