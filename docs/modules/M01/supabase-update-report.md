# M01 Supabase architecture update

Historical record. See [ADR-025](../../adr/025-postgres-work-queue.md) for the current workflow architecture.


[ADR-011](../../adr/ADR-011-supabase-database.md) makes Supabase-managed PostgreSQL the primary database. Supabase CLI and versioned SQL now own migrations. SQLAlchemy remains the planned backend access layer. M04 owns schema, repositories, database roles and RLS policies. Supabase pgvector, Storage and Auth are reserved for the corresponding later modules. The draft-only policy continues to apply.

Application Compose now contains only FastAPI and Redis. Redis remains on the private network. Backend settings accept the Supabase placeholders and reject hosted PostgreSQL URLs without a TLS-enforcing mode. The existing ignored local connection string was updated to require TLS without changing its hostname or database name. The stronger documented setting verifies the CA and hostname. The offline API and CLI need no Supabase connection.

| Check | Result |
| --- | --- |
| Supabase CLI 3.6.0 config validate | Valid and complete, no warnings |
| Ruff lint and formatting, mypy | Passed |
| Pytest | 12 passed, 1 existing dependency deprecation warning |
| CLI doctor | Backend database configuration present, connectivity unchecked |
| Compose config and rebuild | Passed on retry after a registry TLS timeout |
| Compose health, host API smoke, Redis ping | Both services healthy, API responded and Redis returned PONG with no published port |
| Local Supabase runtime and hosted connectivity | Unverified. No local database stack was started and no hosted database access or migrations took place |

The temporary Compose test stack was stopped. The previously created local PostgreSQL volume was left in place. No production schema or policy changes are part of this update.
