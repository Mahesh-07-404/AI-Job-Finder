# ADR-022 Cooperative workflow cancellation and fenced recovery

Historical record. See [ADR-025](025-postgres-work-queue.md) for the current workflow architecture.


Accepted. Retain durable cancellation and bounded execution leases. An expired owner cannot finish. Reclaim idempotent work through maintenance with capped retries and record the decision. Do not forcefully revoke ordinary cancellations or claim exactly-once side effects. External APIs will require their own idempotency or reconciliation guarantees.
