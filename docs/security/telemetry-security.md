# Telemetry security

The structured logger redacts nested credentials and omits raw library messages and traceback text. Keep candidate documents, contact data, draft content, raw queries, headers, bodies, SQL and parameters out of telemetry. Trace attributes are allowlisted. Broker propagation accepts only bounded traceparent, without baggage. Metrics use bounded dimensions and no individual identifiers.

Direct loopback metrics are available without a token for development. The local monitoring profile extends access to private peers when explicitly enabled. Require bearer authorization for staging and production metrics. Grafana and Prometheus host ports bind to loopback. Collector, Tempo and worker metrics ports are private. External OTLP requires an explicitly allowed HTTPS destination. The sender avoids proxy settings, inherited credentials and redirects. Limit production log and audit access. Do not expose operational data to models.
