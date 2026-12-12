"""JSON commands for bounded, local research and document inspection."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID, uuid4

import typer
from pydantic import BaseModel

from apps.config import load_settings
from apps.document_parser import parse_isolated
from apps.research_api import OWNER, search_capabilities
from apps.workflow_service import WorkflowService
from database.connection import Database, database_loop
from sdk.core.errors import HiringIntelligenceError
from sdk.evidence.assessment import DEFERRED
from sdk.research.models import ResearchInput
from sdk.storage.processing import MEDIA, DocumentProcessingError

research_cli = typer.Typer(no_args_is_help=True)
documents_cli = typer.Typer(no_args_is_help=True)
evidence_cli = typer.Typer(no_args_is_help=True)
providers_cli = typer.Typer(no_args_is_help=True)
search_cli = typer.Typer(no_args_is_help=True)
providers_cli.add_typer(search_cli, name="search")


def _call(operation: Callable[[WorkflowService], Awaitable[object]]) -> None:
    async def run() -> object:
        settings = load_settings()
        db = Database(settings)
        try:
            return await operation(WorkflowService(db, settings))
        finally:
            await db.close()

    try:
        result = asyncio.run(run(), loop_factory=database_loop)
        typer.echo(
            result.model_dump_json()
            if isinstance(result, BaseModel)
            else json.dumps(result, default=str)
        )
    except HiringIntelligenceError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None


def submit_cli(payload: ResearchInput, key: str | None) -> None:
    async def submit(service: WorkflowService) -> object:
        if not service.settings.workflow.worker_enabled:
            raise typer.BadParameter("Enable the workflow worker before submission.")
        snapshot = await service.submit(OWNER, payload, key or uuid4().hex)
        return {"run_id": snapshot.id, "state": snapshot.state}

    _call(submit)


@research_cli.command("company")
def company(company_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="research_company", subject_id=company_id), key)


@research_cli.command("status")
def status(run_id: UUID) -> None:
    async def progress(service: WorkflowService) -> object:
        return await service.get_progress(OWNER, run_id)

    _call(progress)


@research_cli.command("result")
def result(run_id: UUID) -> None:
    async def get(service: WorkflowService) -> object:
        snapshot = await service.get_status(OWNER, run_id)
        for task in snapshot.tasks:
            if task.result and task.result.research:
                return task.result.research
        return {"state": snapshot.state}

    _call(get)


@evidence_cli.command("assess")
def assess_claim(claim_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="assess_claim", subject_id=claim_id), key)


@evidence_cli.command("show")
def show_evidence(evidence_id: UUID) -> None:
    async def get(service: WorkflowService) -> object:
        async with service.db.unit_of_work() as work:
            record = await work.evidence.get(evidence_id)
            return record if record and record.claim.category not in DEFERRED else None

    _call(get)


@documents_cli.command("process")
def process(file: Path) -> None:
    media = MEDIA.get(file.suffix.lower().removeprefix("."))
    if not media:
        raise typer.BadParameter("This document format is unsupported.")
    opts = load_settings().storage
    maximum = opts.max_file_size_mb * 1024 * 1024
    try:
        with file.open("rb") as stream:
            parsed = parse_isolated(
                stream.read(maximum + 1),
                media,
                max_bytes=maximum,
                max_pages=opts.max_pages,
                timeout=opts.processing_timeout_seconds,
            )
    except (OSError, DocumentProcessingError):
        raise typer.BadParameter("The document could not be safely parsed.") from None
    typer.echo(
        json.dumps(
            {
                "media_type": parsed.media_type,
                "page_count": parsed.page_count,
                "locators": [section.locator for section in parsed.sections],
                "limitations": parsed.limitations,
            }
        )
    )


@documents_cli.command("show")
def show_document(document_id: UUID) -> None:
    async def get(service: WorkflowService) -> object:
        async with service.db.unit_of_work() as work:
            return await work.documents.get(document_id, OWNER)

    _call(get)


@search_cli.command("doctor")
def search_doctor() -> None:
    settings = load_settings()
    typer.echo(
        json.dumps(
            {
                "enabled": settings.research.enabled,
                "provider": settings.research.search_provider,
                "capabilities": search_capabilities(),
            }
        )
    )
