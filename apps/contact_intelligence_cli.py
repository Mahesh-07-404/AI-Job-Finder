"""Queue and inspect contact intelligence and agent diagnostics."""

from uuid import UUID

import typer

from apps.research_cli import result, submit_cli
from sdk.research.diagnostic import FIXTURE
from sdk.research.models import ResearchInput

cli = typer.Typer(no_args_is_help=True)
cli.command("result")(result)


@cli.command("validate")
def validate(route_id: UUID, key: str | None = None) -> None:
    submit_cli(
        ResearchInput(objective="technical_validation", subject_id=route_id), key
    )


@cli.command("report")
def report(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="contact_report", subject_id=job_id), key)


@cli.command("diagnostic")
def diagnostic(key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="agent_diagnostic", subject_id=FIXTURE), key)
