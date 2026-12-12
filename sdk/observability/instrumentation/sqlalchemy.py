"""SQLAlchemy engine and pool instrumentation without SQL or parameter capture."""

from time import perf_counter
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncEngine

from sdk.observability.errors import classify_exception
from sdk.observability.metrics import get_metrics
from sdk.observability.tracing import end_span, start_child_span

_STACK = "hiring_observability_stack"
_INSTALLED = "hiring_observability_installed"

_OPERATIONS = {
    "select": "select",
    "insert": "insert",
    "update": "update",
    "delete": "delete",
    "begin": "begin",
    "commit": "commit",
    "rollback": "rollback",
    "set": "set",
    "savepoint": "other",
    "release": "other",
    "with": "other",
    "explain": "select",
    "values": "other",
}


def operation(statement: object) -> str:
    """Classify a statement by its leading keyword, never by its content."""
    if not isinstance(statement, str):
        return "other"
    for line in statement.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("--", "/*")):
            continue
        word = stripped.split(None, 1)[0].lower()
        return _OPERATIONS.get(word, "other")
    return "other"


def _sync_engine(engine: AsyncEngine | Engine) -> Engine:
    return engine.sync_engine if isinstance(engine, AsyncEngine) else engine


def _before(
    conn: Any,
    cursor: Any,
    statement: str,
    parameters: Any,
    context: Any,
    executemany: bool,
) -> None:
    stack = conn.info.setdefault(_STACK, [])
    name = operation(statement)
    stack.append(
        (
            name,
            perf_counter(),
            start_child_span(
                "db.operation",
                attributes={"db.operation": name, "db.system": "postgresql"},
                component="database",
            ),
        )
    )


def _after(
    conn: Any,
    cursor: Any,
    statement: str,
    parameters: Any,
    context: Any,
    executemany: bool,
) -> None:
    stack = conn.info.get(_STACK)
    if not stack:
        return
    name, started, current = stack.pop()
    get_metrics().database_operation(name, perf_counter() - started, "success")
    end_span(current)


def _error(exception_context: Any) -> None:
    conn = getattr(exception_context, "connection", None)
    stack = conn.info.get(_STACK) if conn is not None else None
    original = getattr(exception_context, "original_exception", None)
    if not stack:
        return
    name, started, current = stack.pop()
    observation = classify_exception(
        original or RuntimeError("database error"), component="database"
    )
    get_metrics().database_operation(name, perf_counter() - started, "error")
    get_metrics().database_error(name, observation.category.value)
    end_span(current, observation)


def _pool_snapshot(pool: Any) -> None:
    metrics = get_metrics()
    metrics.database_pool("checked_out", float(pool.checkedout()))
    metrics.database_pool("checked_in", float(pool.checkedin()))
    metrics.database_pool("open", float(pool.checkedout() + pool.checkedin()))
    try:
        metrics.database_pool("overflow", float(max(0, pool.overflow())))
    except (AttributeError, TypeError):
        return


def install_sqlalchemy(engine: AsyncEngine | Engine) -> None:
    """Install idempotent listeners on one engine and its connection pool."""
    sync = _sync_engine(engine)
    if getattr(sync, _INSTALLED, False):
        return
    setattr(sync, _INSTALLED, True)
    pool = sync.pool

    def checkout(dbapi_connection: Any, record: Any, proxy: Any) -> None:
        _pool_snapshot(pool)

    def checkin(dbapi_connection: Any, record: Any) -> None:
        _pool_snapshot(pool)

    event.listen(sync, "before_cursor_execute", _before, named=True)
    event.listen(sync, "after_cursor_execute", _after, named=True)
    event.listen(sync, "handle_error", _error, named=True)
    event.listen(pool, "checkout", checkout)
    event.listen(pool, "checkin", checkin)


__all__ = ["install_sqlalchemy", "operation"]
