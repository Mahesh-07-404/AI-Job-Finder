# M02 low-level design

Implement Pydantic value models, string enums, versioned envelopes and generic result unions under sdk.core. Model inputs are validated offline and timestamps normalize to UTC. Domain observations are immutable. Domain ports use async Protocols. Adapters translate operational failures into the SDK exception hierarchy. Expected outcomes use typed result variants.

Treat a recruitment address as a published, evidence-linked route. A verified address in a report additionally needs supported provenance and ownership. Vacancy-specific relationships require job-scoped evidence. Evidence references document structural links. Later modules resolve and assess the records behind them.

Use typed event payloads and explicit policy inputs. Context carries IDs, budget and cancellation state. The SDK owns no database sessions, external clients, background execution or message delivery.
