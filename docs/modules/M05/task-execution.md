# Task execution

1. Submit an allowlisted diagnostic with an idempotency key, optional availability timestamp and priority. The transaction writes the run, events, audit and queue ticket.
2. A worker selects one eligible ticket by descending priority and ascending availability. It locks the row with SKIP LOCKED, reserves budget and records the execution lease before committing.
3. The handler runs outside database transactions. Periodic checks renew the lease and detect cancellation. The task timeout and workflow deadline bound execution.
4. A fenced transaction persists the outcome. The scheduler processes retry timestamps and recovers abandoned attempts. Required failures can end a run. Completed work remains available after partial success.

See [recovery](recovery-strategy.md) and [worker startup](../../runbooks/worker-startup.md).
