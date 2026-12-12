# Retry and cancellation

Retry requires both an idempotent task and a retryable SDK error. A bounded exponential delay with jitter is persisted in PostgreSQL. Retry charges a new reservation. Dispatch uses its own separate bounded backoff and a fenced lease. Worker timers cap waits and attempts; actual handler codes and provider timeouts remain separate concerns.

Cancel queued runs immediately. Running cancellation changes durable state first, blocks new claims, and completes when the running handler returns or its lease is reconciled. The normal cancellation path does not revoke or kill a process. Completion and cancellation serialize through the same row lock. A handler temporarily continues until it reaches the boundary or timeout.
