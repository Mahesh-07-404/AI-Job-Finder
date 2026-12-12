# ADR-021 PostgreSQL workflow aggregate and outbox

Historical record. See [ADR-025](025-postgres-work-queue.md) for the current workflow architecture.


Accepted. PostgreSQL transactions own run snapshots, idempotency, task leases, events, failure records and outbox. Redis is an at-least-once transport. Bounded graphs are stored as versioned snapshots so a row lock can coordinate budget and transitions. Publication uses a separately leased outbox to recover interrupted dispatch without holding a transaction across network I/O. This trades aggregate-level serialization for predictable concurrency semantics at this stage.
