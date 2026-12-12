"""CLI commands for offline source resolution and durable job analysis."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import typer
from pydantic import BaseModel, ValidationError

from apps.config import load_settings
from apps.job_api import OWNER, capabilities
from apps.research_cli import submit_cli
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from sdk.core.errors import HiringIntelligenceError
from sdk.jobs.report import AnalysisInput
from sdk.jobs.resolver import resolve
from sdk.research.models import ResearchInput

jobs_cli = typer.Typer(no_args_is_help=True)
companies_cli = typer.Typer(no_args_is_help=True)


def _encode(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, UUID):
        return str(value)
    raise TypeError


def _print(value: object) -> None:
    typer.echo(json.dumps(value, default=_encode, indent=2))


def _call(operation: Callable[[WorkflowService], Awaitable[object]]) -> None:
    async def run() -> object:
        settings = load_settings()
        if not settings.workflow.worker_enabled or not settings.features.job_analysis:
            raise typer.BadParameter("Enable the configured job analysis worker first.")
        database = Database(settings)
        try:
            return await operation(WorkflowService(database, settings))
        finally:
            await database.close()

    try:
        _print(asyncio.run(run(), loop_factory=database_loop))
    except HiringIntelligenceError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None


def _input(**values: str) -> AnalysisInput:
    try:
        return AnalysisInput.model_validate(values)
    except ValidationError:
        raise typer.BadParameter("The supplied job input is invalid.") from None


@jobs_cli.command("resolve")
def resolve_url(url: str) -> None:
    _print(resolve(_input(url=url)))


@jobs_cli.command("sources")
def list_sources() -> None:
    _print(capabilities())


def _submit(payload: AnalysisInput, key: str | None) -> None:
    async def run(service: WorkflowService) -> object:
        result = await service.submit(OWNER, payload, key or uuid4().hex)
        return {"run_id": result.id, "state": result.state}

    _call(run)


@jobs_cli.command("analyze")
def analyze_url(url: str, key: str | None = None) -> None:
    _submit(_input(url=url), key)


@jobs_cli.command("analyze-text")
def analyze_text(
    file: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    key: str | None = None,
) -> None:
    with file.open("rb") as stream:
        data = stream.read(240001)
    if len(data) > 240000:
        raise typer.BadParameter("The job description file is too large.")
    try:
        description = data.decode("utf-8-sig")
    except UnicodeError:
        raise typer.BadParameter("Use a UTF-8 job description file.") from None
    _submit(_input(description=description), key)


@jobs_cli.command("list")
def list_jobs(
    offset: int = typer.Option(0, min=0, max=10000),
    limit: int = typer.Option(25, min=1, max=100),
) -> None:
    async def run(service: WorkflowService) -> object:
        async with service.db.unit_of_work() as work:
            return await work.jobs.page(offset, limit)

    _call(run)


@jobs_cli.command("result")
def result(run_id: UUID) -> None:
    async def run(service: WorkflowService) -> object:
        snapshot = await service.get_status(OWNER, run_id)
        return next(
            (
                task.result.analysis
                for task in snapshot.tasks
                if task.result and task.result.analysis
            ),
            {"state": snapshot.state},
        )

    _call(run)


@companies_cli.command("show")
def show_company(company_id: UUID) -> None:
    async def run(service: WorkflowService) -> object:
        async with service.db.unit_of_work() as work:
            return await work.companies.get(company_id)

    _call(run)


@jobs_cli.command("classify")
def classify_job(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="classify_job", subject_id=job_id), key)
