# Event-driven architecture

Workflow events are durable versioned records with causal identifiers and safe metadata. They extend the M02 pattern without changing the DomainEvent union or existing ResearchRun schema. Submission persists workflow events and queue tickets in the same database transaction. No event represents email sending. See [queue and recovery](../modules/M05/recovery-strategy.md).
