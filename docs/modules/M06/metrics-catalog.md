# M06 metrics catalog

All application metrics are registered through `sdk/observability/metrics.py`.
Labels are allowlisted or pattern-bound; unknown values collapse to `other` or
`unmatched`. Prometheus also exposes its standard process and Python collectors.

## HTTP

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `http_requests_total` | counter | `method`, `route`, `status_class` | Handled application requests. |
| `http_request_duration_seconds` | histogram | `method`, `route`, `status_class` | Request latency. |
| `http_requests_in_progress` | gauge | `method`, `route` | Concurrent in-flight requests. |
| `application_errors_total` | counter | `component`, `category`, `retryable` | Classified errors. |

`route` is the FastAPI route template or `unmatched`; raw paths are not used as
labels.

## Workflow and tasks

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `workflow_runs_total` | counter | `workflow`, `status` | Terminal runs (`completed`, `partial`, `failed`, `cancelled`, `timed_out`). |
| `workflow_duration_seconds` | histogram | `workflow`, `status` | Creation-to-terminal duration. |
| `workflow_failures_total` | counter | `workflow`, `error_category` | Terminal failures. |
| `workflow_active_runs` | gauge | `workflow` | Durable active runs refreshed by maintenance. |
| `budget_exhaustions_total` | counter | `workflow` | Executions stopped by a budget limit. |
| `task_executions_total` | counter | `task`, `status` | Worker task outcomes. |
| `task_execution_duration_seconds` | histogram | `task` | Task latency. |
| `task_queue_wait_seconds` | histogram | `task` | Durable queue wait before claim. |
| `task_retries_total` | counter | `task` | Scheduled retries. |
| `task_timeouts_total` | counter | `task` | Timed-out tasks. |
| `task_cancellations_total` | counter | `task` | Cancellation acknowledgements. |
| `workflow_queue_depth` | gauge | — | Eligible and scheduled queue tickets. |
| `workflow_failed_tasks` | gauge | — | Durable failed-task records. |
| `execution_recoveries_total` | counter | — | Expired leases recovered. |
| `worker_available` | gauge | — | Recent durable worker heartbeat. |

## Database and storage

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `database_operations_total` | counter | `operation`, `outcome` | Classified SQL operations. |
| `database_operation_duration_seconds` | histogram | `operation` | SQL latency. |
| `database_errors_total` | counter | `operation`, `category` | SQL errors. |
| `database_pool_connections` | gauge | `state` | Pool checkout/checkin/open/overflow. |
| `database_transaction_rollbacks_total` | counter | — | Rollbacks observed. |
| `storage_operations_total` | counter | `operation`, `outcome` | Private storage operations. |
| `storage_operation_duration_seconds` | histogram | `operation` | Storage latency. |
| `storage_errors_total` | counter | `operation` | Storage errors. |

Database operation labels are limited to `select`, `insert`, `update`, `delete`,
`begin`, `commit`, `rollback`, `set` and `other`. No SQL text or parameters are
recorded.

## Provider usage and cost

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `ai_usage_requests_total` | counter | `provider`, `model`, `outcome` | AI requests observed. |
| `ai_usage_tokens_total` | counter | `provider`, `model`, `kind` | Input/output/cached tokens when reported. |
| `ai_usage_duration_seconds` | histogram | `provider`, `model` | AI request latency. |
| `ai_usage_cost_usd_observation` | histogram | `provider`, `model`, `cost_type` | Observed cost distribution; durable accounting remains authoritative. |
| `ai_usage_retries_total` | counter | `provider`, `model` | Provider retries. |
| `research_provider_requests_total` | counter | `provider`, `operation`, `outcome` | Future research provider requests. |
| `research_sources_retrieved_total` | counter | `provider`, `operation` | Sources retrieved. |
| `research_provider_duration_seconds` | histogram | `provider`, `operation` | Research latency. |
| `research_rate_limit_events_total` | counter | `provider`, `operation` | Rate-limit events. |
| `research_cache_events_total` | counter | `provider`, `operation`, `result` | Cache hits/misses. |
| `research_provider_cost_usd_observation` | histogram | `provider`, `operation` | Research cost observations. |
| `verification_routes_total` | counter | `outcome` | Verification outcomes; not-found is truthful. |

## Budgets

| Metric | Type | Labels | Meaning |
| --- | --- | --- | --- |
| `execution_budget_allocated` | histogram | `resource` | Allocated per-run budget. |
| `execution_budget_consumed` | histogram | `resource` | Consumed budget. |
| `execution_budget_utilization_ratio` | histogram | `resource` | Consumed fraction, clamped to 1. |

Budget resources are `requests`, `sources`, `tokens`, `duration` and `cost`.

## Cardinality and privacy rules

- `component` is limited to `api`, `cli`, `worker`, `workflow`, `database`,
  `storage`, `provider`, `security`, `telemetry` (unknown becomes
  `other`).
- Provider and model names are bounded to 64 safe characters.
- No metric label contains an identifier, URL, email, phone number, draft text,
  SQL statement, request body or header value.
- High-cardinality identifiers belong in logs/spans/audit rows, not metric
  labels.
