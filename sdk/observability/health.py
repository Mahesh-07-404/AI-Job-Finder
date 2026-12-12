"""Bounded liveness, readiness and dependency diagnostics."""

from asyncio import timeout
from collections.abc import Awaitable, Callable, Iterable
from datetime import UTC, datetime
from typing import Literal

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.models import HealthComponent, HealthReport, HealthState
from sdk.observability.timers import Stopwatch


async def probe(
    name: str,
    check: Callable[[], Awaitable[HealthState | str]],
    *,
    required: bool = False,
    timeout_seconds: float = 3.0,
    detail: str | None = None,
) -> HealthComponent:
    watch = Stopwatch()
    try:
        async with timeout(timeout_seconds):
            state = await check()
    except TimeoutError:
        return HealthComponent(
            name=name,
            state=HealthState.UNAVAILABLE,
            required=required,
            detail="probe timed out",
            latency_ms=watch.elapsed_ms,
        )
    except Exception:
        return HealthComponent(
            name=name,
            state=HealthState.UNAVAILABLE,
            required=required,
            detail="probe failed",
            latency_ms=watch.elapsed_ms,
        )
    normalized = state if isinstance(state, HealthState) else HealthState(str(state))
    return HealthComponent(
        name=name,
        state=normalized,
        required=required,
        detail=detail,
        latency_ms=watch.elapsed_ms,
    )


def evaluate(components: Iterable[HealthComponent]) -> HealthReport:
    items = tuple(components)
    status: Literal["ok", "degraded", "not_ready"]
    if any(item.required and item.state == HealthState.UNAVAILABLE for item in items):
        status = "not_ready"
    elif any(
        item.state in {HealthState.DEGRADED, HealthState.UNAVAILABLE} for item in items
    ):
        status = "degraded"
    else:
        status = "ok"
    report = HealthReport(
        status=status,
        components=items,
        checked_at=datetime.now(UTC),
    )
    return report


def telemetry_component(
    config: ObservabilityConfig,
    *,
    tracing_status: str,
) -> HealthComponent:
    if not config.enabled:
        return HealthComponent(
            name="telemetry",
            state=HealthState.DISABLED,
            detail="observability disabled",
        )
    state = HealthState.OK if tracing_status == "active" else HealthState.DEGRADED
    if not config.effective_tracing_enabled:
        state = HealthState.DISABLED
    return HealthComponent(
        name="telemetry",
        state=state,
        required=False,
        detail=(
            "tracing active"
            if state == HealthState.OK
            else "tracing disabled or degraded"
        ),
    )
