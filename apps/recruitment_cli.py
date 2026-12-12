"""Local operator commands for evidence-gated recruitment workflows."""

from uuid import UUID

import typer

from apps.job_cli import jobs_cli
from apps.research_cli import _call, providers_cli, submit_cli
from apps.workflow_service import WorkflowService
from sdk.contacts.providers import capabilities
from sdk.research.models import ResearchInput

recruitment_cli = typer.Typer(no_args_is_help=True)
contacts_cli = typer.Typer(no_args_is_help=True)
providers_cli.add_typer(contacts_cli, name="contacts")


@jobs_cli.command("graph")
def graph(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="hiring_graph", subject_id=job_id), key)


@jobs_cli.command("recruitment-rank")
def ranking(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="recruitment_rank", subject_id=job_id), key)


@jobs_cli.command("recruitment-discover")
def discover(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="recruitment_discover", subject_id=job_id), key)


@recruitment_cli.command("routes")
def routes(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="recruitment_rank", subject_id=job_id), key)


@recruitment_cli.command("ownership")
def ownership(route_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="contact_ownership", subject_id=route_id), key)


@recruitment_cli.command("evidence")
def evidence(route_id: UUID) -> None:
    async def report(service: WorkflowService) -> object:
        if not service.settings.features.contact_ownership:
            raise typer.BadParameter("Enable the contact ownership feature.")
        result = await service.recruitment.assess(route_id)
        return {
            "state": result.state,
            "evidence": [
                item.model_dump(mode="json")
                for item in result.assessment.ownership.evidence
            ],
            "contradictions": [
                item.model_dump(mode="json")
                for item in result.assessment.ownership.contradictions
            ],
        }

    _call(report)


@contacts_cli.command("doctor")
def doctor() -> None:
    import json

    typer.echo(json.dumps(capabilities(), indent=2))
