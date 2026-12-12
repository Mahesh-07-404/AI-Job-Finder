# Security baseline

Host API and web bind to loopback. Compose publishes only the API on host loopback. No CORS grants are installed. Pydantic validates configuration and masks optional DSNs. Diagnostics and HTTP errors omit secret values. The API performs no external fetching or arbitrary execution. Lockfiles support change review and CI scans history using Gitleaks. Supabase credentials and privileged keys stay on the backend. Hosted PostgreSQL URLs require TLS and production should verify the hostname and CA. M04 introduces least-privilege runtime roles and RLS where appropriate, backed by application authorization. See the [database architecture](../architecture/database-architecture.md).

Before external access implement authentication, TLS, deployment credentials and tenant isolation. Review dependency advisories and licenses on upgrades. Keep credentials and personal inputs out of logs and model prompts.
