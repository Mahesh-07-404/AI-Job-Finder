# ADR 035 · Local release evidence and production gates

Run deterministic gold fixtures, scoped performance benchmarks and isolated restore checks before any release decision. Keep CI and rehearsal independent of hosted credentials. Block production preparation while any required gate lacks verified evidence. Preserve the PostgreSQL queue and draft-only policy.
