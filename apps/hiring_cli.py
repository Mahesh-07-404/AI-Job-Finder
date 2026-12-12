"""Local CLI for hiring intelligence objectives."""

import asyncio
import json
from uuid import UUID

import typer

from apps.job_cli import companies_cli, jobs_cli
from apps.research_api import OWNER
from apps.research_cli import _call, submit_cli
from apps.workflow_service import WorkflowService
from sdk.research.benchmark import benchmark as run_benchmark
from sdk.research.models import ResearchInput

entities_cli = typer.Typer(no_args_is_help=True)
knowledge_cli = typer.Typer(no_args_is_help=True)


@entities_cli.command("resolve")
def resolve(
    subject_id: UUID, candidate_id: UUID | None = None, job: bool = False
) -> None:
    submit_cli(
        ResearchInput(
            objective="resolve_job" if job else "resolve_company",
            subject_id=subject_id,
            candidate_id=candidate_id,
        ),
        None,
    )


@knowledge_cli.command("index")
def index(document_id: UUID, key: str | None = None, force: bool = False) -> None:
    submit_cli(
        ResearchInput(
            objective="index_document", subject_id=document_id, force_reindex=force
        ),
        key,
    )


@knowledge_cli.command("search")
def search(query: str, mode: str = "hybrid") -> None:
    if mode not in {"lexical", "semantic", "hybrid"}:
        raise typer.BadParameter("Use lexical, semantic or hybrid retrieval.")

    async def run(service: WorkflowService) -> object:
        items = await service.hiring.retrieve(OWNER, query, mode)
        return [item.model_dump(mode="json", exclude={"text"}) for item in items]

    _call(run)


@companies_cli.command("research")
def company_research(company_id: UUID, key: str | None = None) -> None:
    submit_cli(
        ResearchInput(objective="company_intelligence", subject_id=company_id), key
    )


@jobs_cli.command("responsibility")
def responsibility(job_id: UUID, key: str | None = None) -> None:
    submit_cli(
        ResearchInput(objective="recruitment_responsibility", subject_id=job_id), key
    )


@jobs_cli.command("relevance")
def relevance(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="hiring_relevance", subject_id=job_id), key)


@knowledge_cli.command("benchmark")
def benchmark() -> None:
    typer.echo(json.dumps(asyncio.run(run_benchmark()), indent=2))


@jobs_cli.command("intelligence")
def intelligence(job_id: UUID, key: str | None = None) -> None:
    submit_cli(ResearchInput(objective="hiring_intelligence", subject_id=job_id), key)
