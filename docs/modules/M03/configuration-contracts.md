# Configuration contracts

The [environment template](../../../.env.example) enumerates every supported setting and its initial default. Section families include application and logging, Supabase and database, AI, search/extraction, verification, worker and workflow, storage, security, research budgets and feature flags. Security list values use JSON arrays and file types use comma-separated extensions. APP_LOG_LEVEL takes precedence over the legacy LOG_LEVEL in the same source. APP_VERSION is optional and checked against installed package metadata.

Optional providers are disabled by default. Enabled AI needs a provider and model and an appropriate key where required. Search and verification require the selected key. Private storage needs a URL, bucket, allowed file types and backend secret key. External capabilities require explicit opt-in. The opt-in worker uses DATABASE_URL and shares the database pool settings. Its poll interval must be no longer than the heartbeat, and the lease must exceed twice the heartbeat. TASK_TIMEOUT_SECONDS bounds each registered handler independently of renewable leases.

Research limits use a Decimal USD cap. Per-run overrides cannot exceed administrative request, source, token, duration or cost ceilings. An omitted per-run cost inherits the administrator cap. An explicit zero remains zero. Excess raises the SDK BudgetExceededError. ResearchUsage and accounting remain owned by the workflow and providers.

DATABASE_URL accepts PostgreSQL and Psycopg PostgreSQL schemes. Effective access via settings.database_url normalizes the scheme while preserving configured authority, encoded credentials and query. An explicit DB_SSL_MODE must agree with URL sslmode, or it supplies the missing option. Session pooler uses hosted port 5432. Local Supabase can use loopback port 54322 with DB_CONNECTION_MODE=local. No connection check is implied.

Job analysis and company resolution are opt-in feature flags. Job retrieval additionally requires external provider opt-in. JOB_APPROVED_CAREERS_HOSTS accepts a JSON list of exact backend-approved hostnames. Retrieval and timeout settings are listed in the environment template.

Research objectives have individual feature flags. Company source retrieval requires both external access and explicit provider or exact host configuration. WEB_APPROVED_HOSTS is a JSON array of exact approved hosts. Private document parser limits are under STORAGE_MAX_PAGES and STORAGE_PROCESSING_TIMEOUT_SECONDS.

M16–M20 features are opt-in. EMBEDDING_PROVIDER=hash selects the offline lexical-vector baseline. The optional Ollama provider is restricted to loopback. RESEARCH_RELEVANCE_WEIGHTS accepts a JSON object whose effective weights total 100.

Recruitment features are opt-in. Contact discovery needs both external provider permission and an exact CONTACT_APPROVED_HOSTS JSON allowlist. Mailbox deliverability settings are independent.
