# ADR-012 Immutable core domain models

## Status

Accepted.

## Context

Later modules need one representation for jobs, evidence, research and reports.

## Decision

Use frozen Pydantic models, typed UUIDs and UTC-normalized timestamps. Use nullable or explicit unknown values for facts not established.

## Alternatives considered

Dataclasses alone or framework-owned API schemas.

## Rationale

Pydantic supplies deterministic validation, JSON serialization and schema export. Existing packaging and dependencies suffice.

## Consequences and trade-offs

Frozen snapshots use revalidated reconstruction for edits. File and network I/O stay outside the model layer.
