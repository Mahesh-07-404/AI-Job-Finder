"""Local diagnostics for the installed application."""

import asyncio
import json
import platform
import shutil
from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec

import typer

from apps.agent_research_cli import agents, sources
from apps.career_cli import cli as career_cli
from apps.config import SERVICE, VERSION, ConfigurationError, Settings, load_settings
from apps.config_diagnostics import readiness, summary
from apps.contact_intelligence_cli import cli as contact_intelligence_cli
from apps.hiring_cli import entities_cli, knowledge_cli
from apps.job_cli import companies_cli, jobs_cli
from apps.observability_cli import register as register_observability
from apps.recruitment_cli import recruitment_cli
from apps.research_cli import documents_cli, evidence_cli, providers_cli, research_cli
from apps.workflow_cli import worker_cli, workflow_cli
from database.connection import Database, database_loop

app = typer.Typer(no_args_is_help=True, add_completion=False)
config_app = typer.Typer(no_args_is_help=True)
app.add_typer(config_app, name="config")
app.add_typer(workflow_cli, name="workflow")
app.add_typer(career_cli, name="career")
app.add_typer(agents, name="agent-research")
app.add_typer(sources, name="job-sources")
app.add_typer(worker_cli, name="worker")
app.add_typer(jobs_cli, name="jobs")
app.add_typer(companies_cli, name="companies")
app.add_typer(research_cli, name="research")
app.add_typer(entities_cli, name="entities")
app.add_typer(knowledge_cli, name="knowledge")
app.add_typer(recruitment_cli, name="recruitment")
app.add_typer(contact_intelligence_cli, name="contact-intelligence")
app.add_typer(documents_cli, name="documents")
app.add_typer(evidence_cli, name="evidence")
app.add_typer(providers_cli, name="providers")
register_observability(app)
db_app = typer.Typer(no_args_is_help=True)
app.add_typer(db_app, name="db")


async def _database_status(settings: Settings) -> str:
    database = Database(settings)
    try:
        return await database.status()
    finally:
        await database.close()


@db_app.command("status")
def database_status(check: bool = typer.Option(False, "--check")) -> None:
    """Show database configuration and optionally probe the selected database."""
    settings = _load_cli_settings()
    status = (
        asyncio.run(_database_status(settings), loop_factory=database_loop)
        if check
        else "not_tested"
    )
    typer.echo(
        json.dumps(
            {
                "configured": bool(settings.database.url.get_secret_value()),
                "mode": settings.database.connection_mode,
                "database": status,
            }
        )
    )
    if check and status != "connected":
        raise typer.Exit(1)


@db_app.command("doctor")
def database_doctor(check: bool = typer.Option(False, "--check")) -> None:
    """Inspect local configuration and optionally check database reachability."""
    database_status(check)


def _load_cli_settings() -> Settings:
    try:
        return load_settings()
    except ConfigurationError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None


@config_app.command("validate")
def validate_configuration() -> None:
    """Validate local settings without testing connectivity."""
    _load_cli_settings()
    typer.echo("Configuration status: valid")


@config_app.command("show")
def show_configuration() -> None:
    """Show a redacted configuration summary."""
    typer.echo(json.dumps(summary(_load_cli_settings()), indent=2))


@config_app.command("doctor")
def diagnose_configuration() -> None:
    """Show configuration presence and feature readiness."""
    typer.echo(json.dumps(readiness(_load_cli_settings()), indent=2))


@app.command("version")
def version_command() -> None:
    """Show the installed application version."""
    typer.echo(f"{SERVICE} {VERSION}")


@app.command()
def doctor() -> None:
    """Check local prerequisites without contacting external services."""
    python_ok = platform.python_version_tuple()[:2] == ("3", "12")
    python_status = "OK" if python_ok else "FAIL"
    typer.echo(f"Required: Python {platform.python_version()} ({python_status})")
    typer.echo(f"Required: {SERVICE} {VERSION}")
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        typer.echo(f"Required: configuration FAIL. {exc}", err=True)
        settings = None
    if settings is not None:
        typer.echo("Required: configuration OK")

    dependencies_ok = True
    for name in ("fastapi", "pydantic", "pydantic-settings", "typer", "uvicorn"):
        try:
            installed = version(name)
        except PackageNotFoundError:
            installed = "missing"
        available = (
            installed != "missing" and find_spec(name.replace("-", "_")) is not None
        )
        dependencies_ok &= available
        typer.echo(f"Required: {name} {installed} ({'OK' if available else 'FAIL'})")

    docker = "CLI found" if shutil.which("docker") else "CLI unavailable"
    typer.echo(f"Optional: Docker {docker}. Engine reachability unchecked.")
    if settings is not None:
        for name, credential in (("Supabase PostgreSQL", settings.database_url),):
            state = "configured" if credential.get_secret_value() else "not configured"
            typer.echo(f"Optional: {name} {state}. Connectivity unchecked.")

    ready = python_ok and settings is not None and dependencies_ok
    typer.echo(f"Local API/CLI readiness: {'ready' if ready else 'failed'}")
    if not ready:
        raise typer.Exit(1)
