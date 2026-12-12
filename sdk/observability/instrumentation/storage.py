"""Observe actual Storage calls without signing URLs, bodies or object keys."""

from collections.abc import Callable, Coroutine
from functools import wraps
from time import perf_counter
from typing import Any

from sdk.observability.metrics import get_metrics
from sdk.observability.tracing import span


def observe_storage[**P, T](
    operation: str,
) -> Callable[
    [Callable[P, Coroutine[Any, Any, T]]], Callable[P, Coroutine[Any, Any, T]]
]:
    def decorate(
        func: Callable[P, Coroutine[Any, Any, T]],
    ) -> Callable[P, Coroutine[Any, Any, T]]:
        @wraps(func)
        async def call(*args: P.args, **kwargs: P.kwargs) -> T:
            started = perf_counter()
            outcome = "success"
            try:
                with span(
                    "storage." + operation,
                    component="storage",
                    attributes={
                        "operation": operation,
                    },
                ):
                    return await func(*args, **kwargs)
            except Exception:
                outcome = "error"
                raise
            finally:
                get_metrics().storage_operation(
                    operation, perf_counter() - started, outcome
                )

        return call

    return decorate
