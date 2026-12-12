# ADR-024 Durable trace handoff

Historical record. See [ADR-025](025-postgres-work-queue.md) for the current workflow architecture.


Accepted. Persist the submission's bounded W3C parent, propagate only traceparent, and copy the broker message context into the reused worker asyncio runner. Own the tracer provider per process lifecycle. This preserves causality across outbox delays without storing baggage.
