"""Monotonic duration measurement for logs, metrics and spans."""

from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter


class Stopwatch:
    __slots__ = ("_started", "_stopped")

    def __init__(self) -> None:
        self._started = perf_counter()
        self._stopped: float | None = None

    def stop(self) -> float:
        if self._stopped is None:
            self._stopped = perf_counter()
        return self._stopped

    @property
    def elapsed_seconds(self) -> float:
        end = self.stop()
        return max(0.0, end - self._started)

    @property
    def elapsed_ms(self) -> int:
        return round(self.elapsed_seconds * 1000)


@contextmanager
def timed() -> Iterator[Stopwatch]:
    watch = Stopwatch()
    try:
        yield watch
    finally:
        watch.stop()
