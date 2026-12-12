"""Bounded readiness probes shared by the API and the diagnostics CLI."""

from apps.config import Settings
from database.connection import Database
from sdk.observability.configuration import runtime_config
from sdk.observability.health import evaluate, probe, telemetry_component
from sdk.observability.models import HealthComponent, HealthReport, HealthState
from sdk.observability.tracing import tracing_state


def database_state(status: str) -> HealthState:
    return {
        "connected": HealthState.OK,
        "schema_missing": HealthState.UNAVAILABLE,
        "unavailable": HealthState.UNAVAILABLE,
    }.get(status, HealthState.UNAVAILABLE)


async def _worker(database: Database, settings: Settings) -> HealthComponent:
    if not settings.workflow.worker_enabled:
        return HealthComponent(
            name="worker", state=HealthState.DISABLED, required=False
        )
    status = await database.worker_recent(
        seconds=int(settings.workflow.worker_heartbeat_seconds * 2 + 1)
    )
    state = {
        "available": HealthState.OK,
        "stale": HealthState.DEGRADED,
        "not_configured": HealthState.DISABLED,
    }.get(status, HealthState.UNAVAILABLE)
    return HealthComponent(
        name="worker",
        state=state,
        required=False,
        detail={
            "available": "heartbeat observed",
            "stale": "heartbeat is stale",
            "not_configured": "database not configured",
        }.get(status, "heartbeat is unavailable"),
    )


async def readiness_report(settings: Settings, database: Database) -> HealthReport:
    """Evaluate required and optional components without leaking details."""
    database_component = await probe(
        "database",
        lambda: _database(database),
        required=True,
        timeout_seconds=5,
    )
    components = [
        database_component,
        await _worker(database, settings),
        telemetry_component(runtime_config(), tracing_status=tracing_state().status),
    ]
    return evaluate(components)


async def _database(database: Database) -> HealthState:
    return database_state(await database.status())


def health_payload(report: HealthReport, database_status: str) -> dict[str, object]:
    return {
        "status": report.status,
        "database": database_status,
        "checked_at": report.checked_at.isoformat().replace("+00:00", "Z"),
        "components": [
            {
                "name": item.name,
                "state": item.state.value,
                "required": item.required,
                "detail": item.detail,
                "latency_ms": item.latency_ms,
            }
            for item in report.components
        ],
    }
