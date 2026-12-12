"""Queue career jobs and retrieve owner-scoped results."""

from typing import Literal
from uuid import UUID

import typer

from apps.research_api import OWNER
from apps.research_cli import _call, result, status, submit_cli
from apps.workflow_service import WorkflowService
from database.career import CareerRecords
from sdk.core.errors import ResourceNotFoundError
from sdk.research.models import ResearchInput

cli = typer.Typer(no_args_is_help=True)
cli.command("status")(status)
cli.command("result")(result)


@cli.command("queue")
def queue(
    objective: Literal[
        "discover_jobs", "resume_review", "career_match", "career_draft"
    ],
    profile_id: UUID,
    subject_id: UUID,
    key: str | None = None,
) -> None:
    submit_cli(
        ResearchInput(
            objective=objective, subject_id=subject_id, candidate_id=profile_id
        ),
        key,
    )


@cli.command("artifact")
def artifact(run_id: UUID) -> None:
    async def read(service: WorkflowService) -> object:
        if not service.settings.features.candidate_intelligence:
            raise ResourceNotFoundError()
        async with service.db.workflow_transaction() as repo:
            career = CareerRecords(repo)
            await career.scope(OWNER)
            record = await career.artifact(run_id)
        if record is None:
            raise ResourceNotFoundError()
        return record

    _call(read)
