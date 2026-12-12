# Stage 1 Foundation Review

Historical record. See [ADR-025](../adr/025-postgres-work-queue.md) for the current workflow architecture.


Stage 1 is accepted for local development and disposable integration testing. This gate covers the API, CLI, persistence, actual Redis/Celery workflow execution, and optional local telemetry. Hosted readiness is a separate gate.

| Module | Local evidence |
| --- | --- |
| M01 | Monorepo, local application and web workspace, guarded Compose startup |
| M02 | Typed contracts, versioning, provider ports and evidence invariants |
| M03 | Centralized snapshots, precedence, TLS configuration and redacted diagnostics |
| M04 | Private PostgreSQL schema, least-privilege runtime login, migrations and rollback |
| M05 | Real Celery/Redis diagnostic, outbox, retries, cancellation and budget checks |
| M06 | API/worker trace continuity, separate worker scrape, durable audit and local monitoring startup |

## Cross-module consistency

The pure Core SDK does not depend on the application or telemetry infrastructure. API, CLI and workers consume the same settings contract. PostgreSQL remains authoritative for workflow history and audit. Redis is a transport. SQLAlchemy and Psycopg consume the configured Session Pooler URL through M03. The Supabase CLI SQL files remain the schema history. No hosted migration or provider access occurred. The supplied master blueprint was reviewed as an external reference and the draft-only correction continues to govern communication.

## Dependencies and security

The lockfile, lint, strict typing and 104-test disposable suite passed. API and worker instrumentation preserves separate metrics registries and joins traces across dispatch. The schema keeps browser roles out of the private data, evidence claims are source-linked, keys stay backend-only, and telemetry excludes raw request bodies, SQL and exception text. No send or contact discovery capability was added.

## Debt, limits and Stage 2 gate

Hosted connectivity, hosted migration deployment and CI remain pending. Linux prefork hard-kill, remote export, backup recovery, retention automation and production load testing remain open. The Starlette HTTPX deprecation warning is still present. There is no verified blocker for starting M07 locally. Before enabling any live URL retrieval, M07 must implement its own SSRF, redirects, address resolution, source permission and bounded network controls, and preserve explicit unsupported/not-found outcomes. No M07 implementation was begun.
