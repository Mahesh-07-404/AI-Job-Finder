"""structlog processors that establish the stable log contract."""

from collections.abc import MutableMapping
from datetime import UTC, datetime
from typing import Any

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.context import current_context
from sdk.observability.redaction import redact
from sdk.observability.tracing import current_trace_ids

EventDict = MutableMapping[str, Any]


def add_timestamp(logger: object, method_name: str, event_dict: EventDict) -> EventDict:
    event_dict["timestamp"] = (
        datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )
    return event_dict


def add_service_fields(config: ObservabilityConfig) -> Any:
    def processor(logger: object, method_name: str, event_dict: EventDict) -> EventDict:
        event_dict.setdefault("service", config.service_name)
        event_dict.setdefault("service_version", config.service_version)
        event_dict.setdefault("environment", config.environment)
        return event_dict

    return processor


def add_observation_context(
    logger: object, method_name: str, event_dict: EventDict
) -> EventDict:
    for key, value in current_context().as_fields().items():
        event_dict.setdefault(key, value)
    return event_dict


def add_trace_ids(logger: object, method_name: str, event_dict: EventDict) -> EventDict:
    trace_id, span_id = current_trace_ids()
    if trace_id:
        event_dict.setdefault("trace_id", trace_id)
    if span_id:
        event_dict.setdefault("span_id", span_id)
    return event_dict


def redact_event(logger: object, method_name: str, event_dict: EventDict) -> EventDict:
    cleaned = redact(dict(event_dict))
    assert isinstance(cleaned, dict)
    event_dict.clear()
    event_dict.update(cleaned)
    return event_dict


def drop_color_message_key(
    logger: object, method_name: str, event_dict: EventDict
) -> EventDict:
    event_dict.pop("color_message", None)
    return event_dict
