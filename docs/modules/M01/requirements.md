# M01 requirements

Establish the standalone local-first monorepo from the master blueprint and the M01 brief. Provide locked Python and web environments, API liveness and version, CLI diagnostics, development Compose, automated quality gates and architectural documentation.

The brief overrides the blueprint's communication workflow. Future communication is draft-only and tracking is manual. Future modules start with their blueprint prerequisites and gates, subject to the draft-only ADR.

ADR-011 replaces standalone PostgreSQL with hosted Supabase and optional local Supabase CLI. The API and tests stay independent of cloud database connectivity. M04 owns schema and policy work.
