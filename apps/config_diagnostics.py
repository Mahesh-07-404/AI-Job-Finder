"""Safe configuration views for local CLI diagnostics."""

from collections.abc import Mapping

from pydantic import SecretStr

from apps.config import COMMUNICATION_MODE, Settings


def redact(value: object) -> object:
    """Redact structured secrets, authorization metadata and URL-like values."""
    if isinstance(value, SecretStr):
        return "<redacted>" if value.get_secret_value() else "<unset>"
    if isinstance(value, Mapping):
        return {
            str(key): "<redacted>"
            if any(
                marker in str(key).lower().replace("-", "_")
                for marker in (
                    "authorization",
                    "password",
                    "secret",
                    "api_key",
                    "token",
                    "cookie",
                )
            )
            or str(key).lower().endswith(("url", "dsn"))
            else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str) and (
        "://" in value or value.lower().startswith(("bearer ", "basic "))
    ):
        return "<redacted>"
    return value


def summary(settings: Settings) -> object:
    return redact(settings.model_dump(mode="json"))


def readiness(settings: Settings) -> dict[str, object]:
    return {
        "environment": settings.app_env,
        "configuration": "valid",
        "database_provider": "Supabase",
        "database_mode": settings.database.connection_mode,
        "database_url": "configured"
        if settings.database.url.get_secret_value()
        else "not configured",
        "database_connectivity": "not tested",
        "supabase_url": "configured" if settings.supabase.url else "not configured",
        "supabase_secret_key": "configured"
        if settings.supabase.secret_key.get_secret_value()
        else "not configured",
        "ai_configured": settings.ai.enabled,
        "research_configured": settings.research.enabled,
        "verification_configured": settings.verification.enabled,
        "workers_configured": settings.workflow.worker_enabled,
        "planned_features": {
            name: {"configured": configured, "implemented": False, "operational": False}
            for name, configured in settings.features.model_dump().items()
        },
        "communication": COMMUNICATION_MODE,
    }
