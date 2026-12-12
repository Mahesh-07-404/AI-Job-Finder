# Hiring Intelligence

Local-first application for evidence-backed recruitment intelligence. Start with the [repository map](docs/REPOSITORY_MAP.md), [local setup](docs/guides/LOCAL_SETUP.md), or [current release status](docs/reports/FINAL_PRODUCTION_READINESS_REPORT.md).

## Run locally

Use Python 3.12, uv 0.13.13, Node.js 22.13+ and pnpm 11.29.0. Run from the repository root.

```sh
uv sync --locked
uv run hiring-intelligence --help
uv run hiring-intelligence version
uv run hiring-intelligence doctor
uv run hiring-intelligence-api
```

Open http://127.0.0.1:8000/health or http://127.0.0.1:8000/version. Copy .env.example to .env to override defaults. Environment variables take precedence. Version comes from package metadata.

```sh
pnpm install --frozen-lockfile
pnpm --filter @hiring-intelligence/web dev
```

Open http://127.0.0.1:3000. To run the Compose stack, start Docker and stop any host API using port 8000.

```sh
docker compose config --quiet
docker compose up --build --wait
docker compose ps
docker compose logs api
docker compose down
```

API liveness covers the process. Database and worker readiness are reported separately.

## Database setup

### Run the full stack in Docker

Copy `.env.example` to `.env` on a fresh checkout. The public Supabase project URL is prefilled. Supply the shared project's backend-only PostgreSQL Session Pooler `DATABASE_URL` with TLS. Keep the password and any privileged API keys in local configuration.

For development operator sign-in, set `NEXT_PUBLIC_OPERATOR_MODE=true` and a local `WORKFLOW_ADMIN_TOKEN` of at least 32 characters. Enable the feature flags you need, such as `FEATURE_JOB_ANALYSIS=true`. For Supabase Auth mode, configure Auth and its publishable key as described in the [application management review](docs/reports/M41_M45_INTEGRATION_REVIEW.md).

```powershell
docker compose -f compose.yaml -f compose.full.yaml up --build --wait
```

Open the [frontend](http://127.0.0.1:3000) and check [API readiness](http://127.0.0.1:8000/ready) for the database connection and worker heartbeat. The override starts the API, worker, and frontend together. It uses one `DATABASE_URL` for both backend services and never runs hosted migrations on startup. Free ports 3000 and 8000 before starting this stack.

Hosted Supabase supplies the primary PostgreSQL database. The API and tests work with empty Supabase settings. For hosted database configuration, copy the endpoint from the Supabase Connect panel and set the backend-only DATABASE_URL in .env with TLS enabled. Use sslmode=verify-full and the Supabase CA for hostname and certificate verification. See the [database architecture](docs/architecture/database-architecture.md) for details.

For optional local development, install the Supabase CLI and run:

```sh
supabase start
supabase status
supabase stop
```

The local stack is separate from Compose. App schemas and security policies begin in M04. Keep migration SQL under supabase/migrations.

## Core SDK

See the [Core SDK guide](docs/sdk/core-sdk.md) for shared Python contracts and examples.

## Configuration diagnostics

Run `hiring-intelligence config validate`, `hiring-intelligence config show` or `hiring-intelligence config doctor` through uv. See [configuration architecture](docs/architecture/configuration-architecture.md) and the [.env.example](.env.example) template.

## Persistence checks

Start Docker and run `uv run python scripts/test_m04_database.py` for the isolated database suite. `uv run hiring-intelligence db status` reports configuration presence. Adding `--check` requests a connection to the configured target. See the [migration guide](docs/modules/M04/migration-guide.md).

## Background workflows

Run the local diagnostic suite with `uv run python scripts/test_m04_database.py`. See [worker startup](docs/runbooks/worker-startup.md) for PostgreSQL queue migration and opt-in worker startup.

## Observability

Run `uv run hiring-intelligence observability doctor` for dependency and policy
checks, `observability doctor --check` for live readiness, `observability status`
for the redacted snapshot and `observability demo` for a redacted log, metric,
span and audit event. `/metrics` is token-protected outside local development.
The optional Prometheus/Grafana/Tempo profile is documented in
[infrastructure/monitoring](infrastructure/monitoring/README.md). See the
[M06 report](docs/modules/M06/implementation-report.md) and
[Stage 1 review](docs/reports/STAGE_01_FOUNDATION_REVIEW.md).

Local observability startup and diagnostics are documented in the [monitoring runbook](docs/runbooks/monitoring-startup.md). See the [Stage 1 Foundation Review](docs/reports/STAGE_01_FOUNDATION_REVIEW.md).


## Job intelligence

The M07–M10 baseline provides offline URL resolution and durable analysis of supported postings and pasted descriptions. Enable the job analysis and optional company-resolution flags in both API and worker settings. See the [startup, API and CLI examples](docs/reports/M07_M10_INTEGRATION_REVIEW.md).

## Research SDK

M11–M15 add bounded classification, search, content extraction, private document processing and evidence assessment. See the [integration review and commands](docs/reports/M11_M15_INTEGRATION_REVIEW.md).

## Hiring intelligence

M16–M20 add entity review, private knowledge retrieval, evidence-based company profiles and independent recruitment-route relevance. See the [integration review](docs/reports/M16_M20_INTEGRATION_REVIEW.md) for startup, API and CLI details.

## Recruitment routes and publication evidence

M21-M25 add a vacancy graph, comparative route ranking, approved first-party discovery and ownership evidence. See the [integration review](docs/reports/M21_M25_INTEGRATION_REVIEW.md) for startup, API and CLI details.


## Contact intelligence

The local operator can queue a stored route check, a deterministic job report or a synthetic diagnostic with the `contact-intelligence` CLI group. The PostgreSQL worker runs the tasks. The features are opt-in through `FEATURE_EMAIL_VALIDATION`, `FEATURE_CONTACT_REPORTING` and `FEATURE_AGENT_DIAGNOSTIC`. Email validation requires contact ownership. Reporting requires ownership and ranking. DNS requires external access, and mailbox validation additionally requires an authorized ZeroBounce configuration. See the [M26–M30 review](docs/reports/M26_M30_INTEGRATION_REVIEW.md).


## Supervised job research and manual source sync

Enable supervised research for a stored vacancy through the `agent-research` CLI group or versioned operator API. The PostgreSQL worker persists a plan, collection, independent verification and M28 report. The `job-sources` CLI group lists approved Greenhouse boards and queues manual sync by source ID. See the [M31–M35 integration review](docs/reports/M31_M35_INTEGRATION_REVIEW.md) for feature flags and commands.


## Career intelligence

Save a consented profile through the local operator API under `/v1/career`. The `career` CLI queues discovery, résumé skill proposals, matching and draft generation. Results stay in owner-scoped PostgreSQL artifacts. Discovery schedules and in-app alerts each require explicit opt-in. See the [M36–M40 integration review](docs/reports/M36_M40_INTEGRATION_REVIEW.md) for setup and feature flags.


## Application management and authentication

Use `/v1/applications` for manual tracking and `/v1/drafts` for private draft revisions and exports. Follow-up drafts require a manually recorded application date. Enable Supabase Auth for the scoped career API with `SUPABASE_AUTH_ENABLED`, the project URL and the publishable key. See the [M41–M45 review](docs/reports/M41_M45_INTEGRATION_REVIEW.md) for the active feature switches and public boundary.


## Web workspace

Run `pnpm --filter @hiring-intelligence/web dev` alongside the configured API and worker. The workspace provides analysis, contact reports, discovery, profiles, applications, drafts, notifications and provider capability views. Use the [M46–M50 integration review](docs/reports/M46_M50_INTEGRATION_REVIEW.md) for sign-in, browser configuration and test commands.


## Release rehearsal

Run `uv run --locked python -m evaluations.run_release_evaluation`, `uv run --locked python scripts/test_m04_database.py --restore` and `uv run --locked python scripts/smoke_release.py` to verify the local release baseline. See the [final readiness decision](docs/reports/FINAL_PRODUCTION_READINESS_REPORT.md) and [M01–M54 review](docs/reports/FULL_PROJECT_GAP_ANALYSIS.md). Production release remains blocked.
