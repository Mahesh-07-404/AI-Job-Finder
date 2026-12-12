# Event contracts

DomainEvent uses event_type as its discriminator. The envelope carries UUID identifiers, UTC time, optional aggregate ID, correlation ID, wire schema version and event version 1. Pydantic validates the payload for the selected event. Payloads carry internal IDs and minimal metadata.

| Event types | Payload |
| --- | --- |
| job.resolved, job.normalized | Job UUID |
| company.resolved | Company UUID |
| research.started, research.completed, research.partial, research.failed, research.cancelled | Run UUID, optional report UUID, safe error on failure only |
| evidence.recorded | Evidence record and claim UUIDs |
| verification.completed | Verification observation and route UUIDs |
| report.generated | Report and run UUIDs |
| draft.generated, draft.updated | Draft UUID and positive revision |
| application.status_changed | Application UUID, actor UUID, previous/new states and timestamp |

Use TypeAdapter(DomainEvent) to decode events. Publishers and consumers will be introduced with workflow infrastructure. Draft events contain no recipient or message body and no delivery event type exists.
