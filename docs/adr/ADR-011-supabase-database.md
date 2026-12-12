# ADR-011 Supabase database

## Status

Accepted. This updates database-related decisions in the master blueprint and earlier ADRs.

## Context

The user selected Supabase as the project's primary database infrastructure and wants one migration history. M01 must remain usable offline and avoid changes to the hosted database.

## Decision

Use Supabase-managed PostgreSQL for relational data and SQLAlchemy in the backend. Supabase CLI applies version-controlled SQL migrations. Use an optional, separate local Supabase stack. The hosted database also provides the durable queue under [ADR-025](025-postgres-work-queue.md). Enforce TLS for hosted database URLs. Use backend authorization, least-privilege runtime roles and RLS as appropriate. Reserve pgvector, Storage and Auth for their later modules.

## Alternatives considered

A standalone Compose PostgreSQL service with Alembic and a dual Alembic/Supabase migration setup.

## Rationale

One SQL migration history keeps PostgreSQL roles, policies, extensions and tables under the same review and deployment path. Local Supabase supports offline schema work when its images are available.

## Consequences and trade-offs

Local database development uses a separate CLI stack. Hosted runtime requires TLS certificates, credential lifecycle and operational review. M04 owns schema and policy implementation. The draft-only architecture continues to govern messaging.
