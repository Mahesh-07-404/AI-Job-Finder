# M04 engineering report

## A–D. Implementation, files and architecture

M04 adds database/connection.py, models.py, repositories.py, documents.py, errors.py and unit_of_work.py. The private storage adapter and metadata contract live in sdk/storage. FastAPI and Typer expose readiness and configuration diagnostics. The Python distribution, Dockerfile, CI and Makefile include the persistence code and checks. The immutable SDK contracts stay authoritative. M01, M02 and M03 baseline tests passed before implementation.

## E–G. Schema, relationships and migration inventory

The 19 tables are companies, company_domains, jobs, job_versions, research_sources, evidence_claims, evidence_records, recruitment_routes, verification_results, research_runs, reports, report_evidence, report_recruitment_routes, hiring_relationships, outreach_drafts, draft_revisions, applications, application_events and document_assets. See the [schema inventory and indexes](database-schema.md), [relationship diagram](entity-relationships.md) and [migration inventory](migration-guide.md).

## H–J. Connections, repositories and transactions

The async SQLAlchemy engine uses M03 pool and timeout settings and the normalized Psycopg connection string. Hosted use targets the Supabase Session Pooler with TLS. No hosted connection string was disclosed or changed. The explicit unit of work scopes repositories and cleanup. The documented example shows a job save and explicit commit. See [repository contracts and usage](repository-contracts.md).

## K–L. Storage and security

The Supabase adapter validates private bucket state, ownership context, immutable object names, structural file constraints and size limits. It exposes upload, bounded authenticated download, delete and temporary signing. PostgreSQL metadata retains a stable object reference, owner and SHA-256. The use case coordinates object and metadata changes and reconciles partial failures. See [Storage SDK](storage-sdk.md).

The database uses a private schema, backend runtime grants and SQL evidence guards. Runtime cannot update historical evidence or verification. Multi-user Auth and RLS policies are future work. See [security model](security-model.md).

## M. Verified commands

| Check | Result |
| --- | --- |
| M01–M03 baseline | 70 tests passed |
| Locked uv sync and offline Python build | Passed, wheel and source distribution generated |
| Ruff lint and formatting | Passed |
| Mypy apps sdk database tests scripts/test_m04_database.py | Passed, 57 source files |
| Disposable database runner | All 3 migrations, fictional seed and SQL privilege/evidence assertions applied. 72 tests passed, with the existing Starlette HTTPX deprecation warning |
| CLI db status | Session Pooler configured, connectivity reported as not tested |
| Docker Compose local rebuild and smoke | Passed for health and version. Ready returned HTTP 503 without database configuration. Stack stopped after testing |
| Full Supabase CLI stack and hosted CI | Unverified |

## N–O. Local and hosted status

Local PostgreSQL 17.10 was validated with a dedicated restricted runtime login. Storage requests were mocked. Hosted Supabase connectivity remains untested. Hosted migrations were neither previewed nor applied. No hosted bucket, schema, settings or credentials were changed.

## P–R. Limitations and status

Local M04 implementation is complete. See [acceptance criteria](acceptance-criteria.md) for the separate deployment gate. Backup/restore, full Supabase service integration, live bucket behavior and hosted migration privileges require later verification. Company relationships and department data remain in versioned snapshots. Candidate profiles, audit and provider accounting tables are deferred. Document reconciliation is a documented service responsibility. No vector installation, sends, agent execution or background workers are included.

## S. Developer setup

Run `uv sync --locked`, start Docker and run `uv run python scripts/test_m04_database.py`. For ordinary liveness-only operation use `docker compose up --build --wait`. Inspect configuration without a connection using `uv run hiring-intelligence db status`. Use the [migration guide](migration-guide.md) before pointing an environment at persistent data.

## T. M05 readiness

M05 can build workflow transitions on the existing run snapshots, idempotency key, compare-and-set operation and explicit transaction scope. Durable task execution and scheduling were not started.
