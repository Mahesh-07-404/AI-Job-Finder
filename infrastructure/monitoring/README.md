# Local monitoring

M06 ships an optional, local-only monitoring profile. It is never required for
the API, CLI or worker to run, and no telemetry leaves the host unless an
operator explicitly points `OTEL_EXPORTER_OTLP_ENDPOINT` at an authorised
destination and sets `OTEL_EXPORT_ALLOWED=true`.

## Components

| Service | Purpose | Local address |
| --- | --- | --- |
| Prometheus | Scrapes API and worker metrics, evaluates alert rules | http://127.0.0.1:9090 |
| Grafana | Provisioned operations dashboard and Tempo trace search | http://127.0.0.1:3001 |
| OTel Collector | Receives OTLP/HTTP traces from the API and worker | internal only |
| Tempo | Local trace storage | internal only |

All UI ports bind to `127.0.0.1`. Prometheus, Grafana, the collector and Tempo
join the internal `backend` network. Prometheus and Grafana additionally join the UI bridge so Docker can publish their loopback-only ports. The Grafana administrator password defaults
to `local-development-only`; set `GRAFANA_ADMIN_PASSWORD` before starting the
profile and never reuse that default outside a disposable workstation.

## Start

```powershell
# Metrics and traces for API and worker
docker compose --profile worker --profile monitoring up -d --build
```

Set the following in `.env` when the profile is enabled:

```dotenv
TRACING_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318
OTEL_TRACE_SAMPLE_RATE=0.1
MONITORING_ENABLED=true
# Required when the API or worker run outside development/testing.
# Supply a backend-only token of at least 16 characters for protected scraping.
METRICS_TOKEN=
```

The API exposes `/metrics` on its own process. The worker uses
`PROMETHEUS_MULTIPROC_DIR=/var/run/prometheus` plus a dedicated read-only HTTP
server on port `9101` (`METRICS_WORKER_HOST=0.0.0.0` inside the private compose
network). Prometheus scrapes both endpoints.

## Authentication

`METRICS_ENABLED=true` with an empty `METRICS_TOKEN` is a local-development
convenience restricted to loopback or opt-in private monitoring peers. Staging and production configuration requires a token. When a token
is configured, scrape with either header:

```yaml
authorization:
  credentials: "<METRICS_TOKEN>"
```

or `x-metrics-token: <METRICS_TOKEN>`. The worker target is discovered by DNS when that service exists. The example `prometheus.yml` is
deliberately unauthenticated for local use; add the `authorization` block before
enabling a token. The metrics endpoint returns `401` for a wrong token and `404`
when metrics are disabled.

## Retention

| Signal | Setting | Default | Owner |
| --- | --- | --- | --- |
| Prometheus data | `METRICS_RETENTION_DAYS` | 15 days | Compose command line |
| Tempo blocks | `tempo.yaml` `block_retention` | 7 days | Local config |
| Audit rows | `AUDIT_RETENTION_DAYS` | 365 days | Operator role; runtime cannot delete |
| Application logs | `LOG_RETENTION_DAYS` | 7 days | Host log rotation (not shipped) |

The SDK validates retention bounds but does not delete durable records. Log
rotation and audit pruning remain operator responsibilities; the runtime role
has no delete grant on the audit table.

## Dashboards and alerts

Grafana provisions the `Hiring Intelligence — Operations` dashboard with request
rate/latency, workflow outcomes, task outcomes, workflow queue depth, database
latency/pool, error categories, budget utilisation and AI
token observations.

Prometheus loads `prometheus/alerts.yml`. Alert rules are local examples; they
are not wired to a notification receiver. Add an Alertmanager only when a
permitted destination exists.

## Security boundaries

- The collector deletes authorization, cookie and raw SQL statement attributes
  as defence in depth; the SDK already allowlists exported span attributes.
- The SDK never exports request bodies, headers, contact data, drafts, database
  URLs, broker URLs or provider payloads.
- Traces are sampled (`OTEL_TRACE_SAMPLE_RATE`, default `0.1`) and batched with a
  bounded queue.
- The worker metrics server returns only the Prometheus exposition text and
  ignores request paths other than `METRICS_PATH`.
