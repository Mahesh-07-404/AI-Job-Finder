# ADR-025 PostgreSQL workflow queue

Accepted. Supersedes ADR-021 and the transport-specific parts of ADR-022 and ADR-024.

Supabase PostgreSQL is the durable queue for the local-first application. FastAPI writes tickets transactionally with workflow state, events and audit records. An independent asyncio worker claims due tickets in priority order using row locks and SKIP LOCKED. A short advisory lock preserves global run capacity. An opaque lease fences completion, and the worker renews leases while handlers run outside database transactions.

Migration 20261210000700 rebuilds current queued tickets from workflow snapshots and preserves legacy outbox rows for reconciliation. In-flight work keeps its original lease and retry budget. Maintenance locks its keyed schedule row and advances its next timestamp in the same transaction as recovery. Redis, Celery and Beat are no longer runtime dependencies.

Keep pools small and reserve connections for the database and other services. Polling latency and the capacity lock are acceptable for initial scale. Retries can repeat an interrupted handler, so registered handlers require idempotent behavior. Temporary caches should be bounded, process-local, expire on a configurable TTL and carry no secrets or unnecessary personal information. Use PostgreSQL when durable caching is needed. The current workflow has no cache requirement.

See the [cutover and startup runbook](../runbooks/worker-startup.md).
