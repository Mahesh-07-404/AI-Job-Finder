# PostgreSQL worker startup

Install dependencies with `uv sync --locked`. Apply the versioned SQL migrations to a local Supabase instance with `supabase start` and `supabase migration up --local`. Set the backend-only `DATABASE_URL` for the target database, `WORKER_ENABLED=true`, and a local operator token of at least 32 characters in the backend environment to enable the diagnostic API. Hosted connections use the Supabase Session Pooler and TLS. Use the runtime role and budget pool size plus overflow across API and worker processes. With default pools of five plus two overflow, one API and one worker permit up to 14 connections combined. If overriding the API URL, both URLs must address the same schema and database. For host Supabase reached from Docker Desktop, use a container-reachable hostname instead of the container loopback.

Run the API with `uv run hiring-intelligence-api` and the worker in a separate terminal with `uv run python -m apps.worker`. For Compose, after setting equivalent backend environment variables, run `docker compose --profile worker up --build api worker`. Run the integration suite with `uv run python scripts/test_m04_database.py`.

## Existing deployment cutover

Pause submissions and stop legacy consumers and scheduler before switching. Record counts of queued and running workflow steps and inspect the old broker for unmatched work. Preserve volumes and take a database backup. Review `20261210000700_postgres_work_queue.sql` and apply it through the approved Supabase CLI deployment process. Compare backfilled ticket IDs against current queued task snapshots. Start the corrected API and worker after reconciliation. Existing live leases expire naturally if their old workers have stopped, and the worker then applies normal recovery policy. Do not delete the old outbox or broker volume as part of this procedure.

## Operations

The default worker has two execution slots, a three-second poll, a 120-second lease and a 30-second configured heartbeat bound. During execution it checks cancellation and renews the lease at the shorter poll interval. Shutdown stops new polling and drains active handlers. Schedule future diagnostics with the optional `scheduled_at` query parameter (timezone required) and prioritize them with `priority` from -10 to 10. The worker retries eligible failures with bounded backoff. The application currently registers diagnostic handlers and workflow maintenance.
