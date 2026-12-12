# M06 requirements

M06 supplies the observability foundation for every later module. It must be
useful without an external account, safe when a destination is configured, and
unable to silently disable redaction.

## Functional requirements

| ID | Requirement |
| --- | --- |
| OBS-01 | Structured JSON or text logs from API, CLI, worker and workflow components. |
| OBS-02 | Mandatory recursive redaction of credentials, URLs, tokens, JWTs, emails and secret fields. |
| OBS-03 | Request and correlation identifiers on HTTP requests, logs, spans and audit rows. |
| OBS-04 | Correlation propagation through the workflow record and W3C `traceparent`. |
| OBS-05 | Bounded error classification with safe public messages and retryability. |
| OBS-06 | Prometheus metrics for HTTP, workflows, tasks, database, queue, storage, budget and AI usage. |
| OBS-07 | A token-protected metrics endpoint, disabled by default only for local development. |
| OBS-08 | OpenTelemetry tracing with an in-memory fallback and optional OTLP/HTTP export. |
| OBS-09 | Append-oriented audit events persisted with the workflow transaction. |
| OBS-10 | Readiness that distinguishes required database availability from optional worker and telemetry degradation. |
| OBS-11 | `observability doctor`, `observability status` and `observability demo` operator commands. |
| OBS-12 | Optional local Prometheus, Grafana, OTel Collector and Tempo profile. |

## Non-functional requirements

- Provider-independent SDK; no FastAPI imports in pure modules.
- Redaction cannot be disabled by an ordinary environment flag.
- No telemetry leaves the host unless the endpoint is loopback or
  `OTEL_EXPORT_ALLOWED=true`; OTLP endpoints may not embed credentials.
- Metric label cardinality is bounded by allowlists and patterns.
- SQL text, parameters, request bodies, headers, contact data, drafts and
  provider payloads must not be recorded.
- Telemetry failures must not fail application requests or workflow execution.
- Local monitoring is optional; the API, CLI and worker run without it.
- Tests inject isolated configuration snapshots and never depend on ambient
  secrets.

## Out of scope

- M07 URL resolution, job extraction or any domain research workflow.
- Paid observability services.
- Hosted Supabase, hosted telemetry deployment.
- Automatic log rotation, audit deletion or Alertmanager delivery.
- Full auto-instrumentation of arbitrary third-party libraries.
