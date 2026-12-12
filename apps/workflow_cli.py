"""Administrator commands for the local workflow installation."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import timedelta
from uuid import UUID, uuid4

import typer

from apps.config import Settings, load_settings
from apps.workflow_api import OWNER
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from sdk.core.errors import HiringIntelligenceError
from sdk.workflows.models import DiagnosticInput

workflow_cli = typer.Typer(no_args_is_help=True)
worker_cli = typer.Typer(no_args_is_help=True)


def _settings() -> Settings:
    settings = load_settings()
    if (
        settings.app_env not in {"development", "testing"}
        or not settings.workflow.worker_enabled
    ):
        typer.echo("Local workflow administration is disabled.", err=True)
        raise typer.Exit(1)
    return settings


def _call(operation: Callable[[WorkflowService], Awaitable[object]]) -> None:
    async def run() -> None:
        settings = _settings()
        db = Database(settings)
        try:
            value = await operation(WorkflowService(db, settings))
            typer.echo(json.dumps(value, default=_encode, indent=2))
        finally:
            await db.close()

    try:
        asyncio.run(run(), loop_factory=database_loop)
    except HiringIntelligenceError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None


def _encode(value: object) -> object:
    from collections.abc import Mapping
    from datetime import datetime

    from pydantic import BaseModel

    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, (UUID, datetime)):
        return str(value)
    if isinstance(value, Mapping):
        return dict(value)
    raise TypeError("Unsupported diagnostic value.")


@workflow_cli.command("demo")
def demo(
    sample: int = typer.Option(7, min=0, max=1000), key: str | None = None
) -> None:
    if key is not None:
        from pydantic import TypeAdapter, ValidationError

        from sdk.workflows.models import Key

        try:
            TypeAdapter(Key).validate_python(key)
        except ValidationError:
            typer.echo("Invalid idempotency key.", err=True)
            raise typer.Exit(1) from None
    _call(lambda s: s.submit(OWNER, DiagnosticInput(sample=sample), key or uuid4().hex))


@workflow_cli.command("list")
def list_workflows() -> None:
    _call(lambda s: s.list_runs(OWNER))


@workflow_cli.command("status")
def status(run_id: UUID) -> None:
    _call(lambda s: s.get_status(OWNER, run_id))


@workflow_cli.command("cancel")
def cancel(run_id: UUID) -> None:
    _call(lambda s: s.cancel(OWNER, run_id))


@workflow_cli.command("retry")
def retry(run_id: UUID) -> None:
    _call(lambda s: s.retry(OWNER, run_id))


@workflow_cli.command("failed")
def failed() -> None:
    async def get(service: WorkflowService) -> object:
        async with service.db.workflow_transaction() as repo:
            return await repo.failures(OWNER)

    _call(get)


@worker_cli.command("doctor")
def doctor(check: bool = typer.Option(False, "--check")) -> None:
    if not check:
        try:
            settings = load_settings()
        except HiringIntelligenceError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from None
        typer.echo(
            json.dumps(
                {
                    "worker_configured": settings.workflow.worker_enabled,
                    "worker": "not_tested",
                }
            )
        )
        return

    async def probe(service: WorkflowService) -> object:
        options = service.settings.workflow
        database = await service.db.status()
        status: dict[str, object] = {"database": database}
        if database == "connected":
            async with service.db.workflow_transaction() as repo:
                status.update(
                    await repo.diagnostics(
                        service.clock()
                        - timedelta(seconds=options.worker_heartbeat_seconds * 2)
                    )
                )
        return status

    _call(probe)


@worker_cli.command("tick")
def tick() -> None:
    async def maintain(service: WorkflowService) -> object:
        await service.maintain()
        return {"maintenance": "checked"}

    _call(maintain)
