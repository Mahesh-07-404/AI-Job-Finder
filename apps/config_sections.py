"""Typed configuration sections for application composition roots."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from sdk.company.relevance import RelevanceWeights
from sdk.core import ResearchBudget
from sdk.core.errors import BudgetExceededError

type Positive = Annotated[int, Field(gt=0)]
type Nonnegative = Annotated[int, Field(ge=0)]
type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
type LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
type Profile = Literal["development", "testing", "staging", "production"]


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class DatabaseSettings(Section):
    url: SecretStr = SecretStr("")
    connection_mode: Literal["session_pooler", "direct", "local"] = "session_pooler"
    ssl_mode: Literal["require", "verify-ca", "verify-full", "disable"] | None = None
    pool_size: Annotated[int, Field(ge=1, le=100)] = 5
    max_overflow: Annotated[int, Field(ge=0, le=100)] = 2
    pool_timeout_seconds: Positive = 30
    pool_recycle_seconds: Positive = 1800
    connect_timeout_seconds: Positive = 10
    pool_pre_ping: bool = True
    echo: Literal[False] = False


class SupabaseSettings(Section):
    auth_enabled: bool = False
    auth_algorithms: tuple[Literal["ES256", "RS256", "HS256"], ...] = (
        "ES256",
        "RS256",
        "HS256",
    )
    url: HttpUrl | None = None
    publishable_key: SecretStr = SecretStr("")
    secret_key: SecretStr = SecretStr("")


class AISettings(Section):
    enabled: bool = False
    provider: (
        Literal["openai", "gemini", "anthropic", "ollama", "openai_compatible"] | None
    ) = None
    model: Text | None = None
    base_url: HttpUrl | None = None
    ollama_base_url: HttpUrl = HttpUrl("http://127.0.0.1:11434")
    temperature: Annotated[float, Field(ge=0, le=2)] = 0.2
    max_output_tokens: Positive = 4096
    timeout_seconds: Annotated[int, Field(ge=1, le=600)] = 60
    max_retries: Annotated[int, Field(ge=0, le=10)] = 2
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    openai_compatible_api_key: SecretStr = SecretStr("")


class ResearchSettings(Section):
    hiring_graph_max_nodes: Annotated[int, Field(ge=2, le=100)] = 50
    hiring_graph_max_depth: Annotated[int, Field(ge=0, le=5)] = 3
    recruitment_max_routes: Annotated[int, Field(ge=1, le=20)] = 5
    contact_provider_timeout_seconds: Annotated[int, Field(ge=1, le=60)] = 20
    contact_discovery_max_sources: Annotated[int, Field(ge=1, le=10)] = 2
    contact_discovery_max_requests: Annotated[int, Field(ge=1, le=15)] = 8
    contact_approved_hosts: Annotated[tuple[str, ...], Field(max_length=32)] = ()
    relevance_weights: RelevanceWeights = Field(default_factory=RelevanceWeights)
    embedding_provider: Literal["hash", "ollama"] = "hash"
    embedding_model: Literal["all-minilm", "all-minilm:latest"] = "all-minilm"
    embedding_timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 30
    retrieval_top_k: Annotated[int, Field(ge=1, le=20)] = 10
    retrieval_max_context_tokens: Annotated[int, Field(ge=64, le=8000)] = 2000
    enabled: bool = False
    search_provider: Literal["brave", "tavily"] | None = None
    search_max_queries_per_run: Annotated[int, Field(ge=1, le=5)] = 3
    search_max_results: Annotated[int, Field(ge=1, le=100)] = 10
    search_timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 20
    brave_search_api_key: SecretStr = SecretStr("")
    tavily_api_key: SecretStr = SecretStr("")
    firecrawl_api_key: SecretStr = SecretStr("")
    web_extraction_enabled: bool = False
    web_request_timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 20
    web_max_response_bytes: Annotated[int, Field(ge=1, le=50_000_000)] = 5_000_000
    web_approved_hosts: Annotated[tuple[str, ...], Field(max_length=32)] = ()
    web_max_redirects: Annotated[int, Field(ge=0, le=10)] = 3
    web_max_concurrent_requests: Annotated[int, Field(ge=1, le=32)] = 3
    cache_ttl_seconds: Nonnegative = 0
    source_policy: Literal["permitted_only"] = "permitted_only"


class VerificationSettings(Section):
    enabled: bool = False
    provider: Literal["hunter", "zerobounce", "neverbounce"] | None = None
    timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 20
    hunter_api_key: SecretStr = SecretStr("")
    zerobounce_api_key: SecretStr = SecretStr("")
    neverbounce_api_key: SecretStr = SecretStr("")


class WorkflowSettings(Section):
    workflow_admin_token: SecretStr = SecretStr("")
    workflow_max_concurrent_runs: Annotated[int, Field(ge=1, le=32)] = 3
    workflow_max_parallel_steps: Annotated[int, Field(ge=1, le=16)] = 2
    workflow_timeout_seconds: Annotated[int, Field(ge=1, le=3600)] = 300
    job_request_timeout_seconds: Annotated[int, Field(ge=1, le=60)] = 20
    job_max_response_bytes: Annotated[int, Field(ge=1024, le=5000000)] = 1000000
    job_max_redirects: Annotated[int, Field(ge=0, le=5)] = 3
    job_max_concurrent_requests: Annotated[int, Field(ge=1, le=8)] = 3
    job_source_cache_ttl_seconds: Annotated[int, Field(ge=0, le=3600)] = 0
    job_analysis_timeout_seconds: Annotated[int, Field(ge=1, le=180)] = 120
    job_approved_greenhouse_boards: tuple[
        Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,150}$")], ...
    ] = ()
    job_approved_careers_hosts: tuple[str, ...] = ()
    career_discovery_interval_minutes: Annotated[int, Field(ge=0, le=10080)] = 0
    worker_enabled: bool = False
    worker_concurrency: Annotated[int, Field(ge=1, le=64)] = 2
    worker_poll_interval_seconds: Annotated[float, Field(ge=0.1, le=60)] = 3
    worker_lease_seconds: Annotated[int, Field(ge=2, le=600)] = 120
    worker_heartbeat_seconds: Annotated[float, Field(ge=0.1, le=120)] = 30
    task_max_attempts: Annotated[int, Field(ge=1, le=8)] = 3
    task_timeout_seconds: Annotated[int, Field(ge=1, le=180)] = 180
    task_retry_base_delay_seconds: Nonnegative = 5
    task_retry_max_delay_seconds: Positive = 120

    @model_validator(mode="after")
    def validate_worker_intervals(self) -> "WorkflowSettings":
        if (
            not self.worker_poll_interval_seconds
            <= self.worker_heartbeat_seconds
            < self.worker_lease_seconds / 2
        ):
            raise ValueError(
                "Heartbeat must cover polling and be less than half the lease."
            )
        if self.task_retry_base_delay_seconds > self.task_retry_max_delay_seconds:
            raise ValueError("Task retry base delay must not exceed the maximum.")
        return self


class StorageSettings(Section):
    enabled: bool = False
    provider: Literal["supabase"] = "supabase"
    supabase_storage_bucket: Text | None = None
    max_pages: Annotated[int, Field(ge=1, le=200)] = 100
    processing_timeout_seconds: Annotated[int, Field(ge=1, le=120)] = 60
    max_file_size_mb: Annotated[int, Field(ge=1, le=100)] = 10
    allowed_file_types: tuple[
        Literal["pdf", "docx", "txt", "md", "json", "csv"], ...
    ] = (
        "pdf",
        "docx",
        "txt",
    )
    private: Literal[True] = True


class SecuritySettings(Section):
    allowed_origins: tuple[str, ...] = (
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    )
    allow_credentials: bool = False
    max_request_bytes: Positive = 1048576
    data_retention_days: Annotated[int, Field(ge=1, le=3650)] = 30
    allow_public_access: bool = False
    trusted_proxies: tuple[str, ...] = ()
    require_https: bool = True
    redact_secrets: Literal[True] = True
    allow_external_providers: bool = False


class LoggingSettings(Section):
    format: Literal["text", "json"] = "text"


class ObservabilitySettings(Section):
    """Typed M06 settings. Redaction and export boundaries are validated here."""

    enabled: bool = True
    log_redaction_enabled: Literal[True] = True
    metrics_enabled: bool = True
    metrics_path: str = "/metrics"
    metrics_token: SecretStr = SecretStr("")
    metrics_multiprocess_dir: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True,
                min_length=1,
                max_length=240,
                pattern=r"^[^\x00-\x1f]+$",
            ),
        ]
        | None
    ) = None
    metrics_worker_host: str = "127.0.0.1"
    metrics_worker_port: Annotated[int, Field(ge=1, le=65535)] = 9101
    tracing_enabled: bool = False
    otel_service_name: Text = "hiring-intelligence"
    otel_exporter_otlp_endpoint: HttpUrl | None = None
    otel_trace_sample_rate: Annotated[float, Field(ge=0, le=1)] = 0.1
    otel_export_allowed: bool = False
    audit_log_enabled: bool = True
    audit_retention_days: Annotated[int, Field(ge=1, le=3650)] = 365
    monitoring_enabled: bool = False
    log_retention_days: Annotated[int, Field(ge=1, le=3650)] = 7
    metrics_retention_days: Annotated[int, Field(ge=1, le=3650)] = 15
    trace_retention_days: Annotated[int, Field(ge=1, le=3650)] = 7

    @field_validator("metrics_path")
    @classmethod
    def validate_metrics_path(cls, value: str) -> str:
        reserved = {"/", "/health", "/ready", "/version", "/docs", "/openapi.json"}
        if (
            not value.startswith("/")
            or "//" in value
            or value in reserved
            or any(character.isspace() for character in value)
        ):
            raise ValueError("Metrics require a dedicated absolute path.")
        return value

    @field_validator("otel_exporter_otlp_endpoint")
    @classmethod
    def validate_otlp_endpoint(cls, value: HttpUrl | None) -> HttpUrl | None:
        if value is not None and (
            value.username is not None
            or value.password is not None
            or value.query
            or value.fragment
        ):
            raise ValueError("OTLP endpoints must omit credentials and parameters.")
        return value

    @field_validator("metrics_token")
    @classmethod
    def validate_metrics_token(cls, value: SecretStr) -> SecretStr:
        token = value.get_secret_value()
        if token and len(token) < 16:
            raise ValueError("Metrics tokens require at least 16 characters.")
        return value

    @model_validator(mode="after")
    def validate_monitoring_boundary(self) -> Self:
        if self.monitoring_enabled and not self.metrics_enabled:
            raise ValueError("Monitoring requires the metrics endpoint.")
        return self


class FeatureSettings(Section):
    candidate_intelligence: bool = False
    in_app_monitoring: bool = False
    career_drafts: bool = False
    agent_research: bool = False
    job_source_sync: bool = False
    email_validation: bool = False
    contact_reporting: bool = False
    agent_diagnostic: bool = False
    hiring_graph: bool = False
    recruitment_ranking: bool = False
    contact_providers: bool = False
    published_contact_discovery: bool = False
    contact_ownership: bool = False
    entity_resolution: bool = False
    knowledge_retrieval: bool = False
    company_intelligence: bool = False
    recruitment_responsibility: bool = False
    hiring_relevance: bool = False
    role_classification: bool = False
    document_processing: bool = False
    evidence_assessment: bool = False
    job_analysis: bool = False
    company_resolution: bool = False
    company_research: bool = False
    recruitment_intelligence: bool = False
    contact_verification: bool = False
    ai_drafting: bool = False
    job_discovery: bool = False
    profile_matching: bool = False
    application_tracking: bool = False
    rag: bool = False


class BudgetSettings(Section):
    max_requests: Annotated[int, Field(ge=1, le=10000)] = 30
    max_sources: Annotated[int, Field(ge=1, le=10000)] = 20
    max_tokens: Annotated[int, Field(ge=1, le=2_000_000)] = 20000
    max_duration_seconds: Annotated[int, Field(ge=1, le=3600)] = 120
    max_cost_usd: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)] = Decimal("0.10")
    max_retries: Annotated[int, Field(ge=0, le=10)] = 2

    def for_run(self, requested: ResearchBudget | None = None) -> ResearchBudget:
        limits = ResearchBudget(
            max_requests=self.max_requests,
            max_sources=self.max_sources,
            max_tokens=self.max_tokens,
            max_duration_seconds=self.max_duration_seconds,
            max_estimated_cost=self.max_cost_usd,
            currency="USD",
        )
        if requested is None:
            return limits
        limit_fields = (
            "max_requests",
            "max_sources",
            "max_tokens",
            "max_duration_seconds",
        )
        if any(
            getattr(requested, field) > getattr(limits, field) for field in limit_fields
        ):
            raise BudgetExceededError()
        cost = requested.max_estimated_cost
        if cost is not None and (
            requested.currency != "USD" or cost > self.max_cost_usd
        ):
            raise BudgetExceededError()
        return ResearchBudget.model_validate(
            {
                **requested.model_dump(),
                "max_estimated_cost": self.max_cost_usd if cost is None else cost,
                "currency": "USD",
            }
        )
