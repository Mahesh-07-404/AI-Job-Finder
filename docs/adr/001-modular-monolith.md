# ADR-001 Modular monolith

## Status

Accepted.

## Context

Research should scale independently of HTTP response time.

## Decision

Use one backend codebase with independently executable workers.

## Alternatives considered

Synchronous research in HTTP or per-module microservices.

## Rationale

Shared use cases and contract tests reduce duplication.

## Consequences and trade-offs

One dependency graph and release train require deliberate ownership.
