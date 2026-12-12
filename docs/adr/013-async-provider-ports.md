# ADR-013 Asynchronous provider and repository ports

## Status

Accepted.

## Context

Vendors and persistence technologies may change across modules.

## Decision

Use typed structural Protocols with async methods at infrastructure boundaries. Identify provider capabilities and require a concrete response schema for structured model output.

## Alternatives considered

Vendor types in core or nominal adapter inheritance.

## Rationale

Small ports admit plain test doubles. Concrete runtime schemas avoid erasing generic model payloads.

## Consequences and trade-offs

Adapters must implement cancellation and operational error translation. Static typing and contract tests verify conformance.
