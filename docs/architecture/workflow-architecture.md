# Workflow architecture

FastAPI and the CLI write the workflow aggregate, audit and a due ticket in PostgreSQL. Worker slots claim eligible tickets by priority and time, reserve budget, and commit a fenced lease. Registered handlers execute outside PostgreSQL transactions and renew their leases periodically. A fenced completion commits the result and queues dependent work atomically. Database-owned maintenance schedules retries, recovers expired leases and reconciles deadlines. See [ADR-025](../adr/025-postgres-work-queue.md).
