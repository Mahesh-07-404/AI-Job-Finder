# Acceptance criteria

| Gate | Status |
| --- | --- |
| M01–M05 regressions, migration and role checks | Pass locally |
| JSON and console logging, redaction, correlation, safe errors | Pass locally |
| HTTP, workflow, database, queue, storage and budget instrumentation | Pass locally with synthetic/isolated inputs |
| Distributed API-to-worker trace and separate worker scrape | Pass locally |
| Workflow audit rows and failure policy | Pass on disposable PostgreSQL |
| Health/readiness and local CLI | Pass locally |
| Prometheus scrape and 11 alert rules, Grafana provisioning, Collector and Tempo | Pass in local Compose |
| Provider usage and cost contracts | Pass with synthetic data |
| Hosted CI and Supabase, external OTLP, Linux prefork hard-kill | Unverified |
| Non-API performance and load characteristics | Unverified |
