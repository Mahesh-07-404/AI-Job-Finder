# ADR-014 Typed outcomes and safe error details

## Status

Accepted.

## Context

Partial or absent evidence needs a distinct result from a system failure.

## Decision

Use a discriminated result union for expected outcomes and typed exceptions for operational failures. Derive fixed messages and retryability from machine codes.

## Alternatives considered

Exceptions for all misses or one nullable result bag.

## Rationale

Explicit models make unknown outcomes and recoverability visible without allowing raw vendor messages into wire errors.

## Consequences and trade-offs

Boundaries must translate operational exceptions and keep raw validation traces internal.
