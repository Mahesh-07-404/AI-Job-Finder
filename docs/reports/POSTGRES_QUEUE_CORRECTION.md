# PostgreSQL workflow queue correction

## Architecture and scope

Supabase PostgreSQL now stores both application data and durable workflow tickets. FastAPI submits and reports workflow status. A standalone asyncio worker polls by descending priority and ascending eligibility time. It leases and executes registered diagnostic handlers, renews leases, and commits fenced results. A keyed schedule coordinates maintenance across worker instances in the database. Communications remain draft-only, applications remain manually tracked, and recruitment contacts still require traceable evidence and supported hiring ownership. The roadmap retains all 54 module identifiers.

Removed Redis, Celery and Beat services, runtime settings, and dependencies. The refreshed Python lock also removes their unused dependencies, including Kombu, AMQP, Billiard and Vine. PostgreSQL and worker metrics replace broker instrumentation. Structured logs, request and workflow correlation, SQLAlchemy metrics, optional OpenTelemetry, Prometheus and Grafana remain.

## Repository changes

| Area | Changed files |
| --- | --- |
| Runtime | `apps/worker/__main__.py`, `apps/worker/metrics_server.py`, `apps/workflow_*.py`, `apps/config*.py`, observability and CLI composition |
| Persistence and contracts | `database/workflows.py`, `database/connection.py`, `sdk/workflows/models.py`, PostgreSQL queue migration and fixtures |
| Infrastructure | `compose.yaml`, `.env.example`, `pyproject.toml`, `uv.lock`, monitoring dashboards and alert rules |
| Checks | CI, disposable PostgreSQL test runner, worker integration and M03/M05/M06 tests |
| Documentation | README, AGENTS, CLAUDE, architecture, ADR-025, module documentation, roadmap, tracker and runbooks |

## Cutover and startup

Migration `20261210000700_postgres_work_queue.sql` restores current queued tickets and keeps the legacy outbox for reconciliation. Existing running and retry-pending task state stays in the workflow records. The isolated fixture verified a previously published ticket is restored, its attempt count is preserved, and an existing running task is not requeued. A read-only inspection of the local legacy Redis volume via a disposable copy found zero keys. The original volume remains intact. The authorized hosted cutover applied all seven versioned migrations through the Supabase CLI. The hosted queue was empty before the verification workflow.

For a configured local instance, run `uv sync --locked`, `supabase start`, and `supabase migration up --local`. Set the backend-only `DATABASE_URL`, `WORKER_ENABLED=true` and the local operator token before launching these in separate terminals.

```sh
uv run hiring-intelligence-api
uv run python -m apps.worker
```

For Compose, run `docker compose --profile worker up --build api worker`. See the [cutover procedure](../runbooks/worker-startup.md) for reconciling existing data.

## Performance and security

Claims and state updates keep transactions short. The indexed queue and advisory lock protect eligible selection and global capacity. Default polling adds up to roughly three seconds of idle pickup latency before database or capacity delays. Budget API and worker SQLAlchemy connection pools together. Load, throughput and hard network-partition behavior remain unmeasured. A crashed handler can be repeated within its retry budget. The lease fences database completion, and registered handlers must remain idempotent. Future job-discovery schedules belong to later modules.

Queue and schedule tables stay in the private schema with backend runtime grants. Ticket data contains workflow and step identifiers plus scheduling metadata. The runtime can preserve history but cannot delete queue rows or edit legacy outbox entries. Secrets remain backend-only, and diagnostics omit credentials. No workflow cache is needed for the current diagnostics.

## Verification and status

The disposable PostgreSQL suite passed 104 tests. It exercised a separate worker process, live API submission, correlation with an OTLP collector, worker metrics, priority and scheduling, concurrent claims, rollback, graceful drain, retries, cancellation, stale lease rejection, abandoned-attempt recovery, budget limits, progress, and partial results. Ruff, mypy and Compose configuration checks passed. The suite emitted one existing Starlette test-client deprecation warning.

M05 and M06 are complete locally. The API and worker passed a hosted Supabase smoke test using the application runtime role through the TLS Session Pooler. A diagnostic completed with result 22, API readiness reported a connected database, and the worker metrics endpoint returned HTTP 200. Full hosted regression and load testing remain open. M07 has not started.
