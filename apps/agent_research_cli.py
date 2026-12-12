"""Queue supervised research and manually synchronize an approved source."""

from uuid import UUID

import typer

from apps.research_cli import _call, result, status, submit_cli
from apps.workflow_service import WorkflowService
from sdk.research.models import ResearchInput

agents = typer.Typer(no_args_is_help=True)
sources = typer.Typer(no_args_is_help=True)
agents.command("result")(result)
agents.command("status")(status)
sources.command("result")(result)
sources.command("status")(status)


@agents.command("run")
def run(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="agent_research", subject_id=job_id), key)


@sources.command("list")
def list_sources() -> None:
    async def read(service: WorkflowService) -> object:
        return {
            str(identifier): board
            for identifier, board in service.source_boards().items()
        }

    _call(read)


@sources.command("sync")
def sync(source_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="source_sync", subject_id=source_id), key)
