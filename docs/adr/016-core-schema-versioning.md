# ADR-016 Independent schema and event versions

## Status

Accepted.

## Context

Python users, persisted documents and event consumers evolve at different rates.

## Decision

Track SDK, wire model/report, provider-port and event versions separately. Keep initial field names stable and use explicit migrations or adapters for breaking changes.

## Alternatives considered

A single application version or unversioned serialized data.

## Rationale

Independent version boundaries make compatibility decisions explicit and keep package releases decoupled from wire changes.

## Consequences and trade-offs

Strict readers need coordinated upgrades or projections for new emitted fields and enum values.
