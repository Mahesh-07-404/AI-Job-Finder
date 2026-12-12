# Workflow tracing

The API records an allowlisted W3C traceparent on the workflow record. During claim the worker reads that bounded value and opens the execution span under its context. Workflow, correlation and task IDs come from durable records. Task inputs, SQL text, secrets and baggage stay outside the handoff. OTLP export remains optional.
