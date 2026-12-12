"""Operator diagnostics for the observability SDK and local monitoring stack."""

import asyncio
import json
import os
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import typer

from apps.config import ConfigurationError, Settings, load_settings
from apps.observability import build_config
from apps.observability_health import readiness_report
from database.connection import Database, database_loop
from sdk.observability.audit import (
    AuditAction,
    AuditEvent,
    AuditOutcome,
    audit_event,
    emit_audit,
)
from sdk.observability.configuration import configure_runtime
from sdk.observability.context import context_scope
from sdk.observability.logger import configure_logging, flush_logging, get_logger
from sdk.observability.metrics import configure_metrics, get_metrics
from sdk.observability.redaction import REDACTED, redact
from sdk.observability.tracing import configure_tracing

observability_cli = typer.Typer(no_args_is_help=True)

_DEPENDENCIES = ("structlog", "prometheus-client", "opentelemetry-sdk")


def _settings() -> Settings:
    try:
        return load_settings()
    except ConfigurationError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None


def _dependency_checks() -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    for name in _DEPENDENCIES:
        try:
            installed = version(name)
        except PackageNotFoundError:
            installed = ""
        checks.append(
            {
                "name": f"dependency:{name}",
                "status": "ok" if installed else "fail",
                "detail": installed or "not installed",
            }
        )
    return checks


def _config_checks(settings: Settings) -> list[dict[str, str]]:
    config = build_config(settings, "cli")
    checks = [
        {
            "name": "redaction",
            "status": "ok" if config.redaction_enabled else "fail",
            "detail": "mandatory" if config.redaction_enabled else "disabled",
        },
        {
            "name": "metrics",
            "status": "ok" if config.effective_metrics_enabled else "warn",
            "detail": config.metrics_path
            if config.effective_metrics_enabled
            else "disabled",
        },
        {
            "name": "tracing",
            "status": "ok" if config.effective_tracing_enabled else "warn",
            "detail": (
                "exporter configured"
                if config.exporter_configured
                else "in-memory spans"
                if config.effective_tracing_enabled
                else "disabled"
            ),
        },
        {
            "name": "metrics_token",
            "status": "ok" if config.metrics_token else "warn",
            "detail": "configured" if config.metrics_token else "not configured",
        },
        {
            "name": "telemetry_export",
            "status": "ok",
            "detail": (
                "local endpoint"
                if config.otel_endpoint
                and config.otel_endpoint.startswith(
                    ("http://127.0.0.1", "http://localhost")
                )
                else "explicitly permitted"
                if config.otel_export_allowed
                else "no external export"
            ),
        },
    ]
    retention = config.summary()["retention_days"]
    checks.append(
        {
            "name": "retention",
            "status": "ok",
            "detail": json.dumps(retention, sort_keys=True),
        }
    )
    if config.metrics_multiprocess_dir:
        path = Path(config.metrics_multiprocess_dir)
        writable = path.is_dir() and os.access(path, os.W_OK)
        checks.append(
            {
                "name": "multiprocess_metrics",
                "status": "ok" if writable else "fail",
                "detail": "writable" if writable else "missing or not writable",
            }
        )
    return checks


async def _probe(settings: Settings) -> tuple[str, list[dict[str, str]]]:
    database = Database(settings)
    try:
        report = await readiness_report(settings, database)
        return report.status, [
            {"name": item.name, "state": item.state.value} for item in report.components
        ]
    finally:
        await database.close()


@observability_cli.command("status")
def status() -> None:
    """Show the redacted observability configuration and metric names."""
    settings = _settings()
    config = build_config(settings, "cli")
    metrics = get_metrics()
    typer.echo(
        json.dumps(
            {
                "configuration": config.summary(),
                "tracing_status": "not started",
                "registered_metrics": sorted(
                    {
                        line.split(" ", 1)[0].split("{", 1)[0]
                        for line in metrics.render().decode().splitlines()
                        if line and not line.startswith("#")
                    }
                )[:32]
                if metrics.enabled
                else [],
                "redaction_test": redact({"api_key": "demo-value"}),
            },
            indent=2,
            default=str,
        )
    )


@observability_cli.command("doctor")
def doctor(check: bool = typer.Option(False, "--check")) -> None:
    """Validate telemetry dependencies, policy boundaries and optional probes."""
    settings = _settings()
    configure_runtime(build_config(settings, "cli"))
    checks = _dependency_checks() + _config_checks(settings)
    readiness: dict[str, object] | None = None
    if check:
        report_status, components = asyncio.run(
            _probe(settings), loop_factory=database_loop
        )
        readiness = {"status": report_status, "components": components}
        for component in components:
            checks.append(
                {
                    "name": f"probe:{component['name']}",
                    "status": "ok"
                    if component["state"] in {"ok", "disabled"}
                    else "warn",
                    "detail": component["state"],
                }
            )
    failed = any(item["status"] == "fail" for item in checks)
    typer.echo(
        json.dumps(
            {
                "status": "failed" if failed else "ok",
                "checks": checks,
                "readiness": readiness,
            },
            indent=2,
            default=str,
        )
    )
    if failed:
        raise typer.Exit(1)


@observability_cli.command("demo")
def demo(
    fail: bool = typer.Option(False, "--fail", help="Emit a classified failure."),
    persist_audit: bool = typer.Option(
        False,
        "--persist-audit",
        help="Append the demo audit event when a database is configured.",
    ),
) -> None:
    """Emit a redacted log, metric, span and audit event without external calls."""
    settings = _settings()
    config = build_config(settings, "cli")
    configure_runtime(config)
    configure_logging(config)
    configure_metrics(config)
    configure_tracing(config)
    log = get_logger("cli")
    metrics = get_metrics()

    with context_scope(
        request_id="demo-request-0001", correlation_id="demo-correlation-0001"
    ):
        log.info(
            "observability.demo.started",
            component="cli",
            status="started",
            password="not-a-real-secret",
            database_url="postgresql://demo:demo@127.0.0.1/demo",
        )
        metrics.http_request("GET", "/observability/demo", 200, 0.012)
        metrics.workflow_terminal("workflow", "completed", 1.25)
        metrics.database_operation("select", 0.004, "success")
        if fail:
            from sdk.observability.errors import record_error

            record_error(
                RuntimeError("synthetic provider failure"),
                component="provider",
                correlation_id="demo-correlation-0001",
            )
        event = audit_event(
            action=AuditAction.ADMINISTRATIVE_ACTION,
            outcome=AuditOutcome.SUCCEEDED,
            actor_ref="local-operator",
            target_ref="observability-demo",
            correlation_id="demo-correlation-0001",
            occurred_at=datetime.now(UTC),
            metadata={"command": "observability.demo", "failure": fail},
        )
        persisted = "not attempted"
        if persist_audit:
            persisted = asyncio.run(
                _persist(settings, event), loop_factory=database_loop
            )
        emit_audit(event)
        flush_logging()

    rendered = metrics.render().decode()
    samples = [
        line
        for line in rendered.splitlines()
        if line
        and not line.startswith("#")
        and line.split(" ", 1)[0].split("{", 1)[0]
        in {
            "http_requests_total",
            "workflow_runs_total",
            "database_operations_total",
            "application_errors_total",
        }
    ]
    typer.echo(
        json.dumps(
            {
                "status": "emitted",
                "failure_emitted": fail,
                "audit_persisted": persisted,
                "redaction": {
                    "redacted_marker": REDACTED,
                    "sample": redact({"password": "not-a-real-secret"}),
                },
                "metric_samples": samples,
                "note": (
                    "Logs are written to stderr; no external telemetry was contacted."
                ),
            },
            indent=2,
            default=str,
        )
    )


async def _persist(settings: Settings, event: AuditEvent) -> str:
    database = Database(settings)
    try:
        if not settings.database.url.get_secret_value():
            return "skipped: database not configured"
        await database.append_audit(event)
        return "appended"
    except Exception as error:
        return f"failed: {type(error).__name__}"
    finally:
        await database.close()


def register(app: typer.Typer) -> None:
    app.add_typer(observability_cli, name="observability")


__all__ = ["observability_cli", "register"]
