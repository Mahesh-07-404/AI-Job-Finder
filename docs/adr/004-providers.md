# ADR-004 Provider independence

## Status

Accepted.

## Context

Source and model capabilities and terms can change.

## Decision

Place vendors behind narrow application-owned interfaces.

## Alternatives considered

Expose vendor types throughout the application.

## Rationale

Adapters enable controlled replacement and test doubles.

## Consequences and trade-offs

Capabilities may differ and need explicit adapter contracts.
