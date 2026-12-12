# Architecture overview

M01 exposes FastAPI liveness and version, Typer diagnostics and a standalone Next.js page. Configuration and package metadata are shared by Python entry points. Compose runs the API and can run the optional Python worker. Supabase-managed PostgreSQL is the primary database and an optional local Supabase stack runs separately. See the [database architecture](database-architecture.md). See the [HLD](HLD.md) and [module gates](../roadmap/MODULE_TRACKER.md).

M03 centralizes typed backend settings and safe diagnostics. See the [configuration architecture](configuration-architecture.md).
