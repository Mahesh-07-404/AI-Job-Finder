# Observability architecture

M06 keeps observability inside the modular monolith. The SDK is a library, not a
sidecar: API, CLI and worker processes configure the same snapshot and emit the
same bounded vocabulary. The optional Docker `monitoring` profile is an operator
convenience, not an execution dependency.

```text
Settings (apps/config.py)
        │
        ▼
apps.observability.build_config ──► ObservabilityConfig (immutable)
        │
        ├── configure_logging ──► structlog + root JSON/text handler
        ├── configure_metrics ──► Prometheus registry / multiprocess dir
        └── configure_tracing ──► OTel in-memory or OTLP/HTTP exporter
                │
                ├── FastAPI middleware ──► /metrics, correlation, spans
                ├── SQLAlchemy listeners ──► operation/pool metrics
                ├── asyncio worker ──► task metrics, worker metrics server
                ├── HTTP helpers ──► provider/storage observations
                └── Workflow service ──► terminal metrics, spans, audit rows
```

## Trust boundaries

- Configuration and secrets are validated by M03/Pydantic.
- The SDK receives a credential-free snapshot except for the metrics token,
  which is used only by the local HTTP endpoint.
- Telemetry export is loopback-first. Non-loopback OTLP endpoints require
  `OTEL_EXPORT_ALLOWED=true`; endpoint credentials are rejected.
- Logs, audit metadata and trace attributes are redacted or allowlisted before
  leaving the process.
- Audit rows are append-only from the runtime role. Deletion is an operator
  action.
- The worker metrics server binds loopback by default and shares only the
  Prometheus exposition text.

## Process topology

| Process | Metrics endpoint | Tracing | Audit |
| --- | --- | --- | --- |
| API | `/metrics` on the API port | OTel span per request | Workflow transactions |
| Worker | multiprocess `/metrics` on `9101` | Child process spans | Workflow transactions |
| Worker maintenance | Queue and lease metrics | Maintenance span | Workflow transactions |
| CLI | in-memory/demo only | In-memory unless enabled | `demo --persist-audit` |

## Deliberate limits

- No automatic instrumentation of arbitrary libraries.
- No HTTP request/response body capture.
- No SQL text or parameter capture.
- No contact, draft or provider payload capture.
- No paid backend or mandatory collector.
- No runtime deletion of audit rows.
- Alert rules are examples; no notification receiver is configured.
