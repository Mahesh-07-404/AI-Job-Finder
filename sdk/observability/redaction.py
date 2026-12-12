"""Defence-in-depth redaction for logs, traces, audit metadata and diagnostics."""

import re
from collections.abc import Iterable, Mapping
from urllib.parse import parse_qsl, urlsplit

REDACTED = "<redacted>"
REDACTED_EMAIL = "<redacted-email>"
REDACTED_URL = "<redacted-url>"
UNSET = "<unset>"
MAX_DEPTH = 12
MAX_ITEMS = 100
MAX_STRING = 4096

_SENSITIVE_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "session",
    "access_key",
    "connection_string",
    "database_url",
    "redis_url",
    "broker_url",
    "dsn",
    "signature",
    "email",
    "phone",
    "mobile",
    "resume",
    "candidate",
    "draft",
    "body",
)
_SENSITIVE_QUERY = {
    "access_token",
    "apikey",
    "api_key",
    "auth",
    "code",
    "credential",
    "expires",
    "jwt",
    "key",
    "password",
    "secret",
    "sig",
    "signature",
    "token",
    "x-amz-credential",
    "x-amz-security-token",
    "x-amz-signature",
}
_DATABASE_SCHEMES = {
    "postgres",
    "postgresql",
    "postgresql+psycopg",
    "redis",
    "rediss",
    "amqp",
    "amqps",
}
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://[^\s<>\"']+", re.IGNORECASE)
_BEARER = re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE)
_KEY_VALUE = re.compile(
    r"\b(password|passwd|token|secret|api[_-]?key|access[_-]?key)"
    r"\s*[=:]\s*([^\s,;&]+)",
    re.IGNORECASE,
)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_KNOWN_KEYS = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|"
    r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,})\b"
)

_SAFE_ATTRIBUTE_KEYS = frozenset(
    {
        "attempt",
        "cache.hit",
        "component",
        "component.name",
        "db.operation",
        "db.system",
        "error.category",
        "error.code",
        "error.retryable",
        "http.method",
        "http.route",
        "http.status_class",
        "http.status_code",
        "messaging.destination",
        "messaging.system",
        "model.name",
        "operation",
        "outcome",
        "provider.name",
        "retryable",
        "service.name",
        "task.name",
        "task.status",
        "workflow.name",
    }
)


def is_sensitive_key(key: object) -> bool:
    normalized = str(key).lower().replace("-", "_")
    return any(marker in normalized for marker in _SENSITIVE_MARKERS)


def _sanitize_url(match: re.Match[str]) -> str:
    raw = match.group(0)
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return REDACTED_URL
    if parsed.scheme.lower() in _DATABASE_SCHEMES:
        return REDACTED_URL
    if parsed.username is not None or parsed.password is not None:
        return REDACTED_URL
    query = parse_qsl(parsed.query, keep_blank_values=True)
    if any(name.lower() in _SENSITIVE_QUERY for name, _ in query):
        return REDACTED_URL
    return REDACTED_URL


def scrub_text(value: str) -> str:
    """Remove credentials, signed parameters and contact data from text."""
    text = _BEARER.sub(lambda match: f"{match.group(1)} {REDACTED}", value)
    text = _KEY_VALUE.sub(lambda match: f"{match.group(1)}={REDACTED}", text)
    text = _JWT.sub(REDACTED, text)
    text = _KNOWN_KEYS.sub(REDACTED, text)
    text = _URL.sub(_sanitize_url, text)
    text = _EMAIL.sub(REDACTED_EMAIL, text)
    if len(text) > MAX_STRING:
        return text[:MAX_STRING] + "…<truncated>"
    return text


def _mapping(value: Mapping[object, object], depth: int) -> dict[str, object]:
    result: dict[str, object] = {}
    for index, (key, item) in enumerate(value.items()):
        if index >= MAX_ITEMS:
            result["<truncated>"] = "<too-many-fields>"
            break
        name = str(key)
        result[name] = REDACTED if is_sensitive_key(name) else redact(item, depth + 1)
    return result


def _sequence(value: Iterable[object], depth: int) -> list[object]:
    return [redact(item, depth + 1) for item in list(value)[:MAX_ITEMS]]


def redact(value: object, depth: int = 0) -> object:
    """Recursively redact a structured value while preserving its JSON shape."""
    if depth > MAX_DEPTH:
        return "<max-depth>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, bytes):
        return f"<binary:{len(value)} bytes>"
    if hasattr(value, "get_secret_value"):
        secret = value.get_secret_value
        try:
            return REDACTED if secret() else UNSET
        except Exception:
            return REDACTED
    if isinstance(value, Mapping):
        return _mapping(value, depth)
    if isinstance(value, (list, tuple, set, frozenset)):
        return _sequence(value, depth)
    if isinstance(value, BaseException):
        return {
            "type": type(value).__name__,
            "message": "<exception details omitted>",
        }
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        try:
            return redact(dump(mode="json"), depth + 1)
        except Exception:
            return f"<{type(value).__name__}>"
    return scrub_text(str(value))


def redact_mapping(value: Mapping[str, object]) -> dict[str, object]:
    return {
        str(key): REDACTED if is_sensitive_key(key) else redact(item)
        for key, item in value.items()
    }


def redact_headers(headers: Mapping[str, object]) -> dict[str, object]:
    return redact_mapping(headers)


def redact_exception(error: BaseException) -> dict[str, object]:
    return {
        "type": type(error).__name__,
        "message": scrub_text(str(error)),
    }


def safe_telemetry_attributes(
    attributes: Mapping[str, object] | None,
) -> dict[str, str | int | float | bool]:
    """Allowlist exported span attributes and flatten safe primitives."""
    if not attributes:
        return {}
    safe: dict[str, str | int | float | bool] = {}
    for key, value in attributes.items():
        name = str(key)
        if name not in _SAFE_ATTRIBUTE_KEYS or is_sensitive_key(name):
            continue
        if isinstance(value, bool):
            safe[name] = value
        elif isinstance(value, int):
            safe[name] = value
        elif isinstance(value, float):
            safe[name] = round(value, 6)
        elif isinstance(value, str):
            safe[name] = scrub_text(value)[:128]
    return safe


def mask_email(value: str) -> str:
    if _EMAIL.fullmatch(value):
        return REDACTED_EMAIL
    return scrub_text(value)


__all__ = [
    "REDACTED",
    "REDACTED_EMAIL",
    "REDACTED_URL",
    "is_sensitive_key",
    "mask_email",
    "redact",
    "redact_exception",
    "redact_headers",
    "redact_mapping",
    "safe_telemetry_attributes",
    "scrub_text",
]
