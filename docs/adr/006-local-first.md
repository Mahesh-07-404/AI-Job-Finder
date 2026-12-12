# ADR-006 Local-first deployment

## Status

Accepted.

## Context

The first release is a single-user personal workspace.

## Decision

Default to loopback, with local Compose backing services and cloud-independent interfaces.

## Alternatives considered

Public hosted SaaS from the first release.

## Rationale

Local execution lowers exposure and avoids required provider accounts.

## Consequences and trade-offs

Host setup and resource limits vary.
