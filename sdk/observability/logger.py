"""Authoritative structured logging configuration for every process."""

import json
import logging
import sys
from collections.abc import MutableMapping
from threading import Lock
from typing import Any, TextIO, cast

import structlog
from structlog.stdlib import ProcessorFormatter

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.processors import (
    add_observation_context,
    add_service_fields,
    add_timestamp,
    add_trace_ids,
    drop_color_message_key,
    redact_event,
)

_LOCK = Lock()
_HANDLER: logging.Handler | None = None
_MARKER = "_hiring_observability_handler"


def _level(value: str) -> int:
    return getattr(logging, value.upper(), logging.INFO)


def _json_renderer() -> Any:
    def serializer(value: object, **kwargs: object) -> str:
        kwargs.pop("default", None)
        return json.dumps(
            value,
            default=str,
            ensure_ascii=False,
            separators=(",", ":"),
            **cast("dict[str, Any]", kwargs),
        )

    return structlog.processors.JSONRenderer(serializer=serializer)


def _discard_exception(
    logger: object,
    method_name: str,
    event: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    detail = event.pop("exc_info", None)
    event.pop("stack_info", None)
    event.pop("exception", None)
    if detail is True:
        detail = sys.exc_info()
    if isinstance(detail, tuple) and detail and isinstance(detail[0], type):
        event["exception_type"] = detail[0].__name__
    elif isinstance(detail, BaseException):
        event["exception_type"] = type(detail).__name__
    return event


def _foreign_event(
    logger: object,
    method_name: str,
    event: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    event["event"] = "library.log"
    event.pop("positional_args", None)
    return event


def _foreign_processors(config: ObservabilityConfig) -> list[Any]:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        add_timestamp,
        add_service_fields(config),
        add_observation_context,
        add_trace_ids,
        drop_color_message_key,
        _discard_exception,
        redact_event,
    ]


def _structlog_processors(config: ObservabilityConfig) -> list[Any]:
    return [
        *_foreign_processors(config),
        structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
    ]


def configure_logging(
    config: ObservabilityConfig,
    *,
    stream: TextIO | None = None,
) -> logging.Handler:
    """Install exactly one root handler and a shared structlog pipeline."""
    global _HANDLER
    with _LOCK:
        root = logging.getLogger()
        for existing in tuple(root.handlers):
            if getattr(existing, _MARKER, False) or existing is _HANDLER:
                root.removeHandler(existing)
                existing.close()
        target = stream if stream is not None else sys.stderr
        if config.log_format == "json":
            renderer: Any = _json_renderer()
        else:
            renderer = structlog.dev.ConsoleRenderer(
                colors=bool(getattr(target, "isatty", lambda: False)()),
                exception_formatter=structlog.dev.plain_traceback,
            )
        formatter = ProcessorFormatter(
            foreign_pre_chain=[_foreign_event, *_foreign_processors(config)],
            processors=[
                ProcessorFormatter.remove_processors_meta,
                renderer,
            ],
            keep_exc_info=False,
            keep_stack_info=False,
        )
        handler = logging.StreamHandler(target)
        handler.setFormatter(formatter)
        setattr(handler, _MARKER, True)
        root.addHandler(handler)
        root.setLevel(_level(config.log_level))
        _HANDLER = handler

        structlog.configure(
            processors=_structlog_processors(config),
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            logger = logging.getLogger(name)
            logger.handlers.clear()
            logger.propagate = True
        for name in ("sqlalchemy.engine", "sqlalchemy.pool"):
            logging.getLogger(name).setLevel(logging.WARNING)
        return handler


def get_logger(component: str = "application") -> Any:
    """Return a component-bound structured logger."""
    return structlog.get_logger().bind(component=component)


def flush_logging() -> None:
    handler = _HANDLER
    if handler is not None:
        handler.flush()


def configured_handler() -> logging.Handler | None:
    """Expose the installed handler for isolated tests."""
    return _HANDLER
