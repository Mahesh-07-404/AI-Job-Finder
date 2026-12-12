# Queue and recovery

The maintenance schedule has one fixed database key. Its timestamp and maintenance updates commit together. Maintenance expires leases, handles deadlines and enqueues eligible retries from workflow snapshots. A retry receives a new ticket and lease. Results from expired or superseded leases are rejected. Cancellation of queued runs is immediate. Running handlers observe cancellation at a periodic lease check or at completion.

Run history and failure records remain queryable. Retry budgets include abandoned attempts. A crash can interrupt work between the handler and completion commit, so idempotent handlers are required. See [ADR-025](../../adr/025-postgres-work-queue.md).
