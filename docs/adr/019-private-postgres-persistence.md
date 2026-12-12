# ADR-019 Private PostgreSQL persistence

Accepted. Use a private schema, separate runtime grants and async use-case transactions. SQL migrations own constraints. Relational lookup columns support indexed access while versioned JSONB preserves domain facts and historical snapshots. Backend authorization gates user operations.
