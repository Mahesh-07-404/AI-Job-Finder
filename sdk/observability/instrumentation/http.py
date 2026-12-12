"""Outbound HTTP instrumentation with bounded, redacted observations."""

from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

import httpx

from sdk.observability.errors import record_error
from sdk.observability.metrics import get_metrics
from sdk.observability.tracing import span


@contextmanager
def observed_request(provider: str, operation: str) -> Iterator[dict[str, object]]:
    """Observe one outbound request without recording URLs, headers or bodies."""
    started = perf_counter()
    outcome: dict[str, object] = {"status_code": None, "error": False}
    try:
        with span(
            "http.client",
            attributes={
                "http.method": "POST",
                "provider.name": provider,
                "operation": operation,
            },
            component="provider",
        ):
            yield outcome
    except Exception as error:
        outcome["error"] = True
        record_error(error, component="provider")
        raise
    finally:
        elapsed = perf_counter() - started
        status = outcome["status_code"]
        get_metrics().http_request(
            "POST",
            f"/provider/{operation}",
            status if isinstance(status, int) else 500,
            elapsed,
        )


def install_httpx_tracing(client: httpx.AsyncClient, provider: str) -> None:
    """Add request hooks that record provider latency and status classes.

    The hook never reads request content. It is used by provider adapters that
    construct their own clients.
    """

    async def on_request(request: httpx.Request) -> None:
        request.extensions["hiring.observability.started"] = perf_counter()

    async def on_response(response: httpx.Response) -> None:
        started = response.request.extensions.get("hiring.observability.started")
        elapsed = perf_counter() - started if isinstance(started, float) else 0.0
        get_metrics().http_request(
            response.request.method,
            f"/provider/{provider}",
            response.status_code,
            elapsed,
        )

    client.event_hooks["request"].append(on_request)
    client.event_hooks["response"].append(on_response)


__all__ = ["install_httpx_tracing", "observed_request"]
