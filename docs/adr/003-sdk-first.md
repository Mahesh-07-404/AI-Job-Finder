# ADR-003 SDK-first

## Status

Accepted.

## Context

API, CLI and workers need reusable contracts.

## Decision

Place domain contracts in framework-independent SDK packages.

## Alternatives considered

Route-owned business rules or direct CLI-to-database access.

## Rationale

Common types and errors make behavior portable and testable.

## Consequences and trade-offs

Schema evolution requires compatibility discipline.
