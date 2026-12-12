"""Async-safe correlation context with strict identifier validation."""

import json
import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, fields, replace
from uuid import UUID, uuid4

TASK_CONTEXT_HEADER = "x-observability-context"
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]{7,63}$")


def validate_identifier(value: object) -> str | None:
    """Accept an opaque UUID or bounded identifier; reject control characters."""
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate or len(candidate) > 64:
        return None
    try:
        return str(UUID(candidate))
    except ValueError:
        return candidate if _IDENTIFIER.fullmatch(candidate) else None


def new_identifier() -> str:
    return uuid4().hex


def ensure_identifier(value: object) -> tuple[str, bool]:
    """Return a trusted identifier and whether the supplied value was accepted."""
    accepted = validate_identifier(value)
    return (accepted, True) if accepted is not None else (new_identifier(), False)


@dataclass(frozen=True, slots=True)
class ObservationContext:
    request_id: str | None = None
    correlation_id: str | None = None
    workflow_id: str | None = None
    task_id: str | None = None
    attempt_number: int | None = None
    research_run_id: str | None = None

    def as_fields(self) -> dict[str, object]:
        return {
            field.name: value
            for field in fields(self)
            if (value := getattr(self, field.name)) is not None
        }


_EMPTY = ObservationContext()
_CURRENT: ContextVar[ObservationContext] = ContextVar(
    "hiring_observability_context", default=_EMPTY
)


def current_context() -> ObservationContext:
    return _CURRENT.get()


def bind_context(
    *,
    request_id: str | None = None,
    correlation_id: str | None = None,
    workflow_id: str | None = None,
    task_id: str | None = None,
    attempt_number: int | None = None,
    research_run_id: str | None = None,
) -> Token[ObservationContext]:
    """Bind validated values, preserving fields that are not supplied."""
    current = _CURRENT.get()

    def accepted(value: str | None, existing: str | None) -> str | None:
        return existing if value is None else (validate_identifier(value) or existing)

    attempt = current.attempt_number
    if attempt_number is not None and 0 <= attempt_number <= 1000:
        attempt = attempt_number
    return _CURRENT.set(
        replace(
            current,
            request_id=accepted(request_id, current.request_id),
            correlation_id=accepted(correlation_id, current.correlation_id),
            workflow_id=accepted(workflow_id, current.workflow_id),
            task_id=accepted(task_id, current.task_id),
            attempt_number=attempt,
            research_run_id=accepted(research_run_id, current.research_run_id),
        )
    )


def reset_context(token: Token[ObservationContext]) -> None:
    _CURRENT.reset(token)


@contextmanager
def context_scope(
    *,
    request_id: str | None = None,
    correlation_id: str | None = None,
    workflow_id: str | None = None,
    task_id: str | None = None,
    attempt_number: int | None = None,
    research_run_id: str | None = None,
) -> Iterator[ObservationContext]:
    token = bind_context(
        request_id=request_id,
        correlation_id=correlation_id,
        workflow_id=workflow_id,
        task_id=task_id,
        attempt_number=attempt_number,
        research_run_id=research_run_id,
    )
    try:
        yield _CURRENT.get()
    finally:
        reset_context(token)


def request_context(
    request_id: object = None,
    correlation_id: object = None,
) -> tuple[ObservationContext, bool, bool]:
    """Create an isolated HTTP context and report header acceptance."""
    request, request_ok = ensure_identifier(request_id)
    supplied_correlation = validate_identifier(correlation_id)
    if supplied_correlation is not None:
        correlation, correlation_ok = supplied_correlation, True
    else:
        correlation, correlation_ok = new_identifier(), False
    return (
        ObservationContext(request_id=request, correlation_id=correlation),
        request_ok,
        correlation_ok,
    )


def task_context(
    *,
    request_id: object = None,
    correlation_id: object = None,
    workflow_id: object = None,
    task_id: object = None,
    attempt_number: object = None,
    research_run_id: object = None,
) -> ObservationContext:
    """Build a worker context from trusted message metadata."""
    request, _ = ensure_identifier(request_id)
    correlation, _ = ensure_identifier(correlation_id)
    attempt = (
        attempt_number
        if isinstance(attempt_number, int) and 0 <= attempt_number <= 1000
        else None
    )
    return ObservationContext(
        request_id=request,
        correlation_id=correlation,
        workflow_id=validate_identifier(workflow_id),
        task_id=validate_identifier(task_id),
        attempt_number=attempt,
        research_run_id=validate_identifier(research_run_id),
    )


def encode_task_context(context: ObservationContext) -> str:
    """Serialize only the allowlisted correlation fields for a broker header."""
    return json.dumps(context.as_fields(), separators=(",", ":"), sort_keys=True)


def decode_task_context(value: object) -> ObservationContext | None:
    if not isinstance(value, str) or not value or len(value) > 1024:
        return None
    try:
        payload = json.loads(value)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, Mapping):
        return None
    allowed = {
        "request_id",
        "correlation_id",
        "workflow_id",
        "task_id",
        "attempt_number",
        "research_run_id",
    }
    if set(payload) - allowed:
        return None
    return task_context(**{key: payload.get(key) for key in allowed})
