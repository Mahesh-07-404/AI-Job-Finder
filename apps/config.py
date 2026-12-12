"""Central settings hierarchy and trusted configuration loading."""

import json
import os
from collections.abc import Mapping
from importlib.metadata import version
from ipaddress import ip_address, ip_network
from pathlib import Path
from typing import Final, Literal, Protocol, Self
from urllib.parse import parse_qs, urlsplit, urlunsplit

from dotenv import dotenv_values
from pydantic import (
    Field,
    HttpUrl,
    SecretStr,
    TypeAdapter,
    ValidationError,
    model_validator,
)
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from apps.config_sections import (
    AISettings,
    BudgetSettings,
    DatabaseSettings,
    FeatureSettings,
    LoggingSettings,
    LogLevel,
    ObservabilitySettings,
    Profile,
    ResearchSettings,
    Section,
    SecuritySettings,
    StorageSettings,
    SupabaseSettings,
    Text,
    VerificationSettings,
    WorkflowSettings,
)
from sdk.core.errors import ConfigurationError as SDKConfigurationError

SERVICE = "hiring-intelligence"
VERSION = version(SERVICE)
COMMUNICATION_MODE: Final = "draft-only"
PRODUCT_POLICIES: Final = frozenset(
    {
        "draft-only",
        "public-recruitment-contacts-only",
        "evidence-required",
        "no-guessed-addresses",
        "independent-verification",
        "authorized-sources-only",
        "model-output-cannot-override-policy",
    }
)


class _RuleViolation(ValueError):
    """A fixed configuration message authored in this module."""


class SecretsProvider(Protocol):
    """Read a named secret using a protected representation."""

    def get_secret(self, name: str) -> SecretStr | None: ...


class ConfigurationError(SDKConfigurationError):
    """Expose only known setting groups and fixed troubleshooting guidance."""

    def __init__(self, groups: tuple[str, ...] = (), hint: str = "") -> None:
        super().__init__()
        self.groups = groups
        self.hint = hint

    def __str__(self) -> str:
        scope = f" Fields: {', '.join(self.groups)}." if self.groups else ""
        return (
            "Invalid application configuration. Review .env.example."
            + scope
            + (f" {self.hint}" if self.hint else "")
        )


def _loopback(host: str) -> bool:
    return host.lower() == "localhost" or ip_address(host).is_loopback


def _local_host(host: str) -> bool:
    """Recognize loopback and local service names without resolving DNS."""
    if host.lower() in {"localhost", "127.0.0.1", "::1", "otel-collector"}:
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)

    app_name: Text = "Hiring Intelligence"
    app_env: Profile = "development"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_debug: bool = False
    app_timezone: Literal["UTC"] = "UTC"
    log_level: LogLevel = "INFO"
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    supabase: SupabaseSettings = Field(default_factory=SupabaseSettings)
    ai: AISettings = Field(default_factory=AISettings)
    research: ResearchSettings = Field(default_factory=ResearchSettings)
    verification: VerificationSettings = Field(default_factory=VerificationSettings)
    workflow: WorkflowSettings = Field(default_factory=WorkflowSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)
    budgets: BudgetSettings = Field(default_factory=BudgetSettings)
    features: FeatureSettings = Field(default_factory=FeatureSettings)

    @property
    def database_url(self) -> SecretStr:
        """Return the effective Psycopg URL to an authorized composition root."""
        raw = self.database.url.get_secret_value()
        if not raw:
            return SecretStr("")
        if any(char.isspace() for char in raw) or "#" in raw:
            raise _RuleViolation("Encode database URL credentials and omit fragments.")
        url = urlsplit(raw)
        if url.scheme not in {"postgresql", "postgresql+psycopg"} or not url.hostname:
            raise _RuleViolation("Expected a PostgreSQL URL.")
        port = url.port
        options = parse_qs(url.query, keep_blank_values=True)
        if options.keys() & {"host", "hostaddr", "service", "servicefile"}:
            raise _RuleViolation("Database authority must be specified in the URL.")
        modes = options.get("sslmode", [])
        local = url.hostname == "localhost" or url.hostname in {"127.0.0.1", "::1"}
        if self.database.connection_mode == "local" and not local:
            raise _RuleViolation("Local database mode requires a loopback host.")
        if (
            self.database.connection_mode == "session_pooler"
            and not local
            and port not in (None, 5432)
        ):
            raise _RuleViolation("The session pooler uses port 5432.")
        configured = self.database.ssl_mode
        if len(modes) > 1 or (modes and configured and modes[0] != configured):
            raise _RuleViolation("Conflicting database TLS modes.")
        mode = configured or (modes[0] if modes else None)
        local_dev = local and self.app_env in {"development", "testing"}
        if mode not in {"require", "verify-ca", "verify-full"} and not (
            local_dev and mode in {None, "disable"}
        ):
            raise _RuleViolation("Database TLS is required.")
        query = url.query
        if configured and not modes:
            query = (
                f"{query}&sslmode={configured}" if query else f"sslmode={configured}"
            )
        return SecretStr(
            urlunsplit(("postgresql+psycopg", url.netloc, url.path, query, ""))
        )

    @model_validator(mode="after")
    def validate_deployment(self) -> Self:
        # Validate the effective URL without storing or logging its plaintext.
        _ = self.database_url
        deployed = self.app_env in {"staging", "production"}
        if not _loopback(self.app_host) and not self.security.allow_public_access:
            raise _RuleViolation(
                "APP_HOST requires an explicit public-access decision."
            )
        if deployed and (self.app_debug or not self.security.require_https):
            raise _RuleViolation("Deployment requires HTTPS and disabled debug mode.")
        if (
            deployed
            and not _loopback(self.app_host)
            and not self.security.trusted_proxies
        ):
            raise _RuleViolation("Deployment binding requires a trusted proxy.")
        for proxy in self.security.trusted_proxies:
            if ip_network(proxy, strict=False).prefixlen == 0:
                raise _RuleViolation("A trusted proxy cannot cover the entire network.")
        for origin in self.security.allowed_origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username is not None
                or url.path
                or url.query
                or url.fragment
                or (deployed and url.scheme != "https" and not _loopback(url.hostname))
            ):
                raise _RuleViolation("Configure explicit HTTP(S) frontend origins.")
        for url_setting in (
            self.ai.base_url,
            self.ai.ollama_base_url,
            self.supabase.url,
        ):
            if url_setting and (
                url_setting.username is not None
                or url_setting.query
                or url_setting.fragment
            ):
                raise _RuleViolation(
                    "Service endpoints must omit credentials and query parameters."
                )
        if (
            self.supabase.url
            and self.supabase.url.scheme != "https"
            and (deployed or not _loopback(self.supabase.url.host or ""))
        ):
            raise _RuleViolation("Supabase requires HTTPS outside local development.")
        return self

    @model_validator(mode="after")
    def validate_capabilities(self) -> Self:
        ai_keys = {
            "openai": self.ai.openai_api_key,
            "gemini": self.ai.gemini_api_key,
            "anthropic": self.ai.anthropic_api_key,
            "openai_compatible": self.ai.openai_compatible_api_key,
        }
        if self.ai.enabled:
            provider = self.ai.provider
            if not provider or not self.ai.model:
                raise _RuleViolation("AI requires a provider and model.")
            if provider in ai_keys and not ai_keys[provider].get_secret_value().strip():
                raise _RuleViolation("AI requires the selected provider's key.")
            if provider == "openai_compatible" and self.ai.base_url is None:
                raise _RuleViolation("OpenAI-compatible AI requires an endpoint.")
            endpoint = (
                self.ai.ollama_base_url if provider == "ollama" else self.ai.base_url
            )
            if (
                isinstance(endpoint, HttpUrl)
                and endpoint.scheme != "https"
                and (
                    self.app_env in {"staging", "production"}
                    or not _loopback(endpoint.host or "")
                )
            ):
                raise _RuleViolation("The AI endpoint requires HTTPS.")
        search_keys = {
            "brave": self.research.brave_search_api_key,
            "tavily": self.research.tavily_api_key,
        }
        verification_keys = {
            "hunter": self.verification.hunter_api_key,
            "zerobounce": self.verification.zerobounce_api_key,
            "neverbounce": self.verification.neverbounce_api_key,
        }
        for enabled, selected, keys in (
            (self.research.enabled, self.research.search_provider, search_keys),
            (self.verification.enabled, self.verification.provider, verification_keys),
        ):
            if enabled and (
                selected is None or not keys[selected].get_secret_value().strip()
            ):
                raise _RuleViolation(
                    "An enabled provider requires its selected API key."
                )
        if (
            self.ai.enabled
            or self.research.enabled
            or self.research.web_extraction_enabled
            or self.verification.enabled
            or self.storage.enabled
        ) and (not self.security.allow_external_providers or self.app_env == "testing"):
            raise _RuleViolation(
                "Provider configuration requires explicit external access."
            )
        if self.workflow.worker_enabled and not self.database_url.get_secret_value():
            raise _RuleViolation("Workers require a database connection configuration.")
        if self.supabase.auth_enabled and not (
            self.supabase.url
            and self.supabase.publishable_key.get_secret_value().strip()
            and self.supabase.auth_algorithms
            and self.supabase.url.path in {"", "/", None}
            and not self.supabase.url.query
            and not self.supabase.url.fragment
            and not self.supabase.url.username
            and not self.supabase.url.password
        ):
            raise _RuleViolation(
                "Supabase Auth requires a project root and a publishable key."
            )
        if self.storage.enabled and not (
            self.supabase.url
            and self.supabase.secret_key.get_secret_value().strip()
            and self.storage.supabase_storage_bucket
            and self.storage.allowed_file_types
        ):
            raise _RuleViolation(
                "Storage requires a private bucket, credentials and allowed types."
            )
        if (self.features.ai_drafting and not self.ai.enabled) or (
            self.features.contact_verification and not self.verification.enabled
        ):
            raise _RuleViolation(
                "Configured features require their corresponding capability settings."
            )
        return self

    @model_validator(mode="after")
    def validate_observability(self) -> Self:
        obs = self.observability
        deployed = self.app_env in {"staging", "production"}
        if deployed and self.logging.format != "json":
            raise _RuleViolation("Deployments require structured JSON logging.")
        if deployed and obs.metrics_enabled:
            if not obs.metrics_token.get_secret_value():
                raise _RuleViolation("Deployments require a protected metrics token.")
        endpoint = obs.otel_exporter_otlp_endpoint
        if obs.tracing_enabled and endpoint is not None:
            host = endpoint.host or ""
            if not _local_host(host) and not obs.otel_export_allowed:
                raise _RuleViolation(
                    "External telemetry export requires OTEL_EXPORT_ALLOWED."
                )
            if endpoint.scheme != "https" and not _local_host(host):
                raise _RuleViolation("External telemetry export requires HTTPS.")
        return self


def _environment_fields() -> dict[str, tuple[str, ...]]:
    entries: dict[str, tuple[str, ...]] = {
        name.upper(): (name,)
        for name in Settings.model_fields
        if name.startswith("app_")
    }
    entries |= {"APP_LOG_LEVEL": ("log_level",), "LOG_LEVEL": ("log_level",)}
    sections: tuple[tuple[str, str, type[Section]], ...] = (
        ("database", "DB_", DatabaseSettings),
        ("supabase", "SUPABASE_", SupabaseSettings),
        ("ai", "AI_", AISettings),
        ("research", "RESEARCH_", ResearchSettings),
        ("verification", "CONTACT_VERIFICATION_", VerificationSettings),
        ("workflow", "", WorkflowSettings),
        ("storage", "STORAGE_", StorageSettings),
        ("security", "SECURITY_", SecuritySettings),
        ("logging", "LOG_", LoggingSettings),
        ("budgets", "RESEARCH_", BudgetSettings),
        ("features", "FEATURE_", FeatureSettings),
    )
    for section, prefix, model in sections:
        for field in model.model_fields:
            unprefixed = (
                field.endswith("_api_key")
                or section != "features"
                and field.startswith(
                    (
                        "search_",
                        "web_",
                        "ollama_",
                        "supabase_",
                        "embedding_",
                        "retrieval_",
                        "recruitment_",
                        "contact_",
                        "hiring_graph_",
                    )
                )
            )
            key = (("" if unprefixed else prefix) + field).upper()
            if section == "database" and field == "url":
                key = "DATABASE_URL"
            entries[key] = (section, field)
    entries |= {
        "OBSERVABILITY_ENABLED": ("observability", "enabled"),
        "LOG_REDACTION_ENABLED": ("observability", "log_redaction_enabled"),
        "METRICS_ENABLED": ("observability", "metrics_enabled"),
        "METRICS_PATH": ("observability", "metrics_path"),
        "METRICS_TOKEN": ("observability", "metrics_token"),
        "PROMETHEUS_MULTIPROC_DIR": (
            "observability",
            "metrics_multiprocess_dir",
        ),
        "METRICS_WORKER_HOST": ("observability", "metrics_worker_host"),
        "METRICS_WORKER_PORT": ("observability", "metrics_worker_port"),
        "TRACING_ENABLED": ("observability", "tracing_enabled"),
        "OTEL_SERVICE_NAME": ("observability", "otel_service_name"),
        "OTEL_EXPORTER_OTLP_ENDPOINT": (
            "observability",
            "otel_exporter_otlp_endpoint",
        ),
        "OTEL_TRACE_SAMPLE_RATE": ("observability", "otel_trace_sample_rate"),
        "OTEL_EXPORT_ALLOWED": ("observability", "otel_export_allowed"),
        "AUDIT_LOG_ENABLED": ("observability", "audit_log_enabled"),
        "AUDIT_RETENTION_DAYS": ("observability", "audit_retention_days"),
        "MONITORING_ENABLED": ("observability", "monitoring_enabled"),
        "LOG_RETENTION_DAYS": ("observability", "log_retention_days"),
        "METRICS_RETENTION_DAYS": ("observability", "metrics_retention_days"),
        "TRACE_RETENTION_DAYS": ("observability", "trace_retention_days"),
    }
    return entries


class EnvironmentSecrets:
    """Read selected environment values as protected strings."""

    def __init__(self, values: Mapping[str, str | None]) -> None:
        self._values = values

    def get_secret(self, name: str) -> SecretStr | None:
        value = self._values.get(name)
        return SecretStr(value) if value else None


def load_settings(
    *,
    overrides: Mapping[str, object] | None = None,
    env_file: Path | None = Path(".env"),
    environ: Mapping[str, str] | None = None,
    profile: Profile | None = None,
) -> Settings:
    """Load a single, immutable settings snapshot from explicitly scoped sources."""
    process = {
        key.upper(): value
        for key, value in (os.environ if environ is None else environ).items()
    }
    explicit = {key.upper(): value for key, value in (overrides or {}).items()}
    fields = _environment_fields()
    secret_keys = {
        key
        for key in fields
        if key.endswith(("_KEY", "_API_KEY"))
        or key
        in {
            "DATABASE_URL",
            "WORKFLOW_ADMIN_TOKEN",
            "METRICS_TOKEN",
        }
    }
    try:
        selected = (
            profile
            if profile is not None
            else explicit.get("APP_ENV", process.get("APP_ENV"))
        )
        file = (
            dotenv_values(env_file, encoding="utf-8", interpolate=False)
            if env_file is not None and selected not in ("test", "testing")
            else {}
        )
        if selected is None:
            selected = file.get("APP_ENV")
        if explicit.keys() - (fields.keys() | {"APP_VERSION"}):
            raise _RuleViolation("Unknown trusted configuration override.")
        merged: dict[str, object] = {}
        for layer in () if selected in {"test", "testing"} else (file, process):
            normalized = {
                key.upper(): value for key, value in layer.items() if value is not None
            }
            if "LOG_LEVEL" in normalized and "APP_LOG_LEVEL" not in normalized:
                normalized["APP_LOG_LEVEL"] = normalized["LOG_LEVEL"]
            secrets: SecretsProvider = EnvironmentSecrets(normalized)
            for key, raw_value in normalized.items():
                merged[key] = (
                    secrets.get_secret(key) or SecretStr("")
                    if key in secret_keys
                    else raw_value
                )
        if "LOG_LEVEL" in explicit and "APP_LOG_LEVEL" not in explicit:
            explicit["APP_LOG_LEVEL"] = explicit["LOG_LEVEL"]
        merged.update(explicit)
        if selected is not None:
            merged["APP_ENV"] = "testing" if selected == "test" else selected
        if merged.get("APP_VERSION", VERSION) != VERSION:
            raise _RuleViolation("Version must match the installed package.")
        values: dict[str, object] = {}
        groups: dict[str, dict[str, object]] = {}
        for key, path in fields.items():
            if key not in merged or key == "LOG_LEVEL":
                continue
            value: object = merged[key]
            if key in {
                "DB_ECHO",
                "SECURITY_REDACT_SECRETS",
                "STORAGE_PRIVATE",
                "OBSERVABILITY_ENABLED",
                "LOG_REDACTION_ENABLED",
                "METRICS_ENABLED",
                "TRACING_ENABLED",
                "OTEL_EXPORT_ALLOWED",
                "AUDIT_LOG_ENABLED",
                "MONITORING_ENABLED",
            }:
                value = TypeAdapter(bool).validate_python(value)
            if key == "RESEARCH_RELEVANCE_WEIGHTS" and value == "":
                continue
            if key in {
                "SECURITY_ALLOWED_ORIGINS",
                "SECURITY_TRUSTED_PROXIES",
                "JOB_APPROVED_CAREERS_HOSTS",
                "JOB_APPROVED_GREENHOUSE_BOARDS",
                "SUPABASE_AUTH_ALGORITHMS",
                "WEB_APPROVED_HOSTS",
                "CONTACT_APPROVED_HOSTS",
                "RESEARCH_RELEVANCE_WEIGHTS",
            } and isinstance(value, str):
                value = json.loads(value)
            if key == "STORAGE_ALLOWED_FILE_TYPES" and isinstance(value, str):
                value = tuple(item.strip() for item in value.split(",") if item.strip())
            if value == "" and key in {
                "SUPABASE_URL",
                "DB_SSL_MODE",
                "AI_PROVIDER",
                "AI_MODEL",
                "AI_BASE_URL",
                "SEARCH_PROVIDER",
                "CONTACT_VERIFICATION_PROVIDER",
                "SUPABASE_STORAGE_BUCKET",
                "OTEL_EXPORTER_OTLP_ENDPOINT",
                "PROMETHEUS_MULTIPROC_DIR",
            }:
                continue
            if len(path) == 1:
                values[path[0]] = value
            else:
                groups.setdefault(path[0], {})[path[1]] = value
        return Settings.model_validate(values | groups)
    except ValidationError as error:
        known = {name for name in Settings.model_fields}
        safe = {
            str(item["loc"][0])
            for item in error.errors(include_input=False, include_context=False)
            if item["loc"] and item["loc"][0] in known
        }
        hints = (
            item.get("ctx", {}).get("error")
            for item in error.errors(include_input=False)
        )
        hint = next(
            (str(item) for item in hints if isinstance(item, _RuleViolation)), ""
        )
        raise ConfigurationError(tuple(sorted(safe)), hint) from None
    except _RuleViolation as error:
        raise ConfigurationError(hint=str(error)) from None
    except (ValueError, OSError, TypeError):
        raise ConfigurationError() from None
