# ADR-023: Observability SDK and local monitoring boundary

Historical record. See [ADR-025](025-postgres-work-queue.md) for the current workflow architecture.


- Status: Accepted
- Date: 2026-12-10
- Supersedes: none
- Related: ADR-006 local-first, ADR-010 data minimization, ADR-017 central configuration, ADR-018 configuration secrets, ADR-021 workflow outbox

## Context

M01–M05 established a modular monolith with a provider-independent SDK, a FastAPI
composition root, a Celery worker and durable PostgreSQL workflows. Operators
could run the API, worker and scheduler, but logs were not centrally structured,
correlation identifiers were not propagated across HTTP/Redis/Celery, and there
was no bounded application metrics, tracing or audit surface.

The blueprint's M06 gate requires run identifiers, mandatory redaction and error
metrics. The repository is local-first: no paid observability service may be
required, and no telemetry may leave the host unless an operator explicitly
enables and permits a destination.

## Decision

1. Put the provider-independent SDK in `sdk/observability`. It depends only on
   the standard library, `structlog`, `prometheus-client` and the OpenTelemetry
   API/SDK. Composition roots (`apps/`) translate `Settings` into an immutable
   `ObservabilityConfig` snapshot and call the SDK.
2. Make redaction a construction invariant. `LOG_REDACTION_ENABLED` is typed as
   `Literal[True]`; `ObservabilityConfig` rejects `redaction_enabled=False`.
   There is no ordinary environment switch that disables redaction.
3. Use one correlation context (`ObservationContext`) with allowlisted fields:
   request, correlation, workflow, task, attempt and research run identifiers.
   Identifiers are validated and length-bounded. Broker headers carry only this
   allowlist plus W3C trace headers.
4. Emit structured logs, Prometheus metrics and OpenTelemetry spans from the same
   bounded vocabulary. Metric labels are allowlisted or pattern-validated; raw
   SQL, parameters, URLs, headers, contacts, drafts and provider payloads are
   never recorded.
5. Keep telemetry optional at runtime. Structured redacted logging is configured
   even when `OBSERVABILITY_ENABLED=false`; the switch controls metrics and
   tracing only. Telemetry failures degrade observability, never the application.
6. Store audit events in `hiring.audit_events` with select/insert grants only.
   Workflow audit rows share the workflow transaction. The runtime role has no
   delete grant; retention is operator-controlled.
7. Ship an optional Docker Compose `monitoring` profile with Prometheus, Grafana,
   an OTel Collector and Tempo. It is never required for API, worker or CLI
   execution. Collector and Grafana ports bind to loopback.

## Consequences

- Local development gets deterministic logs, `/metrics`, spans in memory and a
  doctor command without any external account.
- Operators may opt into the monitoring profile or an authorised OTLP endpoint.
  External export additionally requires `OTEL_EXPORT_ALLOWED=true`.
- Application code carries a small, explicit instrumentation surface. Not every
  third-party library is auto-instrumented; SQLAlchemy, Redis, HTTP and Celery
  integration is deliberate and testable.
- Prometheus prefork metrics require a shared `PROMETHEUS_MULTIPROC_DIR` and a
  dedicated worker HTTP server. The worker metrics endpoint is read-only.
- Audit retention, log rotation and hosted telemetry remain operational
  responsibilities, not runtime features.

## Rejected alternatives

- A paid SaaS observability backend as a hard dependency.
- A global `LOG_REDACTION_ENABLED=false` escape hatch.
- Monkey-patching Redis or HTTP clients to capture payloads.
- Storing audit rows in application logs only, without a durable trail.
- Scraping SQL text or provider request bodies to enrich traces.
