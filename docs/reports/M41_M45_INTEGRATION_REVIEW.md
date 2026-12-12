# M41–M45 integration review

| Module | Implemented baseline | Open acceptance |
| --- | --- | --- |
| M41 | Draft revisions, conflict detection, archive, restore, regenerate and export | Browser copy workflow and richer search |
| M42 | Manual status, history, notes, interview and reminder timestamps, counts by status | Reminder delivery and richer timeline events |
| M43 | Confirmed-date follow-up with deterministic wording and idempotent persistence | Interview and offer variants and AI |
| M44 | Versioned REST routes, OpenAPI and typed Python and TypeScript clients | Exhaustive client coverage and code-generation checks |
| M45 | Supabase Auth verification and owner-scoped career management | Live Auth and Storage acceptance and isolated access to remaining legacy routes |

The SQL migration adds application details and append-only draft revisions and enables application row-level security. Deploy migrations through the existing Supabase CLI procedure after approving a target. The milestone verification uses a disposable PostgreSQL database and simulated authentication and storage. Hosted Supabase remains untouched. M46 remains unstarted.

## Configuration

Set `SUPABASE_AUTH_ENABLED=true`, `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` to enable the authenticated career surface. `SUPABASE_AUTH_ALGORITHMS` can narrow the project allowlist. Set `FEATURE_APPLICATION_TRACKING=true` for application operations. Existing candidate and draft feature switches remain required. The existing operator token is accepted only in local mode. The API exposes OpenAPI at `/openapi.json`.

## Verified checks

| Check | Result |
| --- | --- |
| `python scripts/test_m04_database.py` | 245 passed on disposable PostgreSQL. All eleven migrations, seed and privilege checks passed. One Starlette test-client deprecation warning. |
| `ruff check .` and `ruff format --check .` | Passed. |
| `mypy apps sdk database engines providers tests scripts/test_m04_database.py` | Passed across 209 source files. |
| OpenAPI generation | 96 route paths generated. Bearer security present on the account, application, draft history and career artifact routes checked. |
| `pnpm --filter @hiring-intelligence/web typecheck` | Passed. |
| `docker compose config --quiet`, dependency lock check and wheel build | Passed. |

The integration fixture checked draft conflicts, historical and regenerated revisions, manual application status, grounded follow-up, and owner isolation across profiles, drafts and applications. The Auth transport fixture checked algorithm, issuer, audience, expiry and role rejection and the requirement for an authoritative provider response. Deployment and live-provider validation remain open.
