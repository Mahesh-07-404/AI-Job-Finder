# ADR-007 Draft-only communication

## Status

Accepted.

## Context

The M01 brief supersedes sending provisions in the master blueprint.

## Decision

Support personalized subject/message and follow-up drafts, editing/copy/export, and manual tracking. Remove Gmail API, Graph email, email OAuth, inbox access, SMTP, automatic sends and follow-ups, send/approve endpoints and delivery approval state.

## Alternatives considered

Blueprint's individually approved sending or automated follow-ups.

## Rationale

The user controls communication outside the system.

## Consequences and trade-offs

The product cannot observe delivery or replies. M41 depends on M40 alone after removal of provider credentials. M43 retains M41–M42. M49 covers AI and research providers only.
