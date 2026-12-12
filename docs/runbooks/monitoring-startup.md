# Start local monitoring

Set MONITORING_ENABLED=true and use the monitoring Compose profile. For tracing, set TRACING_ENABLED=true, OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 and a sampling rate. Run `docker compose --profile monitoring up -d --build api prometheus grafana otel-collector tempo`. Use the worker profile only with an approved database. UI ports are Prometheus 9090 and Grafana 3001, both on host loopback. See [configuration details](../../infrastructure/monitoring/README.md).
