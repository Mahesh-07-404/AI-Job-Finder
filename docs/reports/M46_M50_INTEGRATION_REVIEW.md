# M46–M50 integration review

| Module | Delivered baseline | Open acceptance |
| --- | --- | --- |
| M46 | Responsive shell, shared controls, session sign-in and route navigation | Full component catalog and account recovery flows |
| M47 | Typed research and career screens, progress and local operator report submission | Authenticated research exposure, richer job/company pages and complete history |
| M48 | Route statuses, evidence interactions, fallback links and bounded graph relationships | Expanded graph controls and real-data report evaluation |
| M49 | Read-only provider, worker and budget settings | Editable provider and model configuration, live checks and usage dashboard |
| M50 | Repository-scoped defensive review, cache and browser controls, regression checks | Live environment and production release validation |

No database migrations were added. Hosted Supabase and third-party data services were not modified. M51 remains outside scope.

## Running locally

Start the existing API and worker with `apps.config.load_settings`. Run `pnpm --filter @hiring-intelligence/web dev`. The frontend defaults to `http://127.0.0.1:8000` for API calls. To override it, set `NEXT_PUBLIC_API_URL` to a trusted HTTPS origin or HTTP loopback. Match the frontend origin in `SECURITY_ALLOWED_ORIGINS`.

For local operator research, set `NEXT_PUBLIC_OPERATOR_MODE=true` for the web process and use the backend local operator token at sign-in. For user sign-in, supply `NEXT_PUBLIC_SUPABASE_URL` and a Supabase `sb_publishable_…` key and enable the backend Supabase Auth mode. Use the frontend app’s own `.env.local` or process environment for Next.js settings. The authenticated mode retains the M45 restriction on legacy analysis and reports. Provider configuration remains backend managed.

## Verified checks

| Check | Result |
| --- | --- |
| `python scripts/test_m04_database.py` | 247 passed on disposable PostgreSQL. All eleven migrations, seed and privilege checks passed. One existing Starlette test-client deprecation warning. |
| Ruff formatting and lint, strict mypy | Passed. Mypy checked 211 Python source files. |
| Web TypeScript and ESLint | Passed. |
| Vitest | Three tests passed for safe links, text rendering and client request handling. |
| Playwright | Two Chromium tests passed using mocked API responses. Checks include operator sign-in, analysis and report navigation, fallback links, mobile layout and a mobile axe scan with no violations in the selected rules. |
| Next.js production build | Passed. |
| Compose configuration and uv lock | Passed. |
| Dependency audits | pnpm reported no known advisories. pip-audit reported no known advisories in 47 exported runtime dependencies. |
| Scoped secret-pattern scan | No matches in scanned application, SDK, persistence, documentation or migration files. Local environment and generated dependency/build directories were excluded. |

Desktop rendering was inspected with a browser screenshot. Browser fixtures simulate Auth and provider responses. The database fixture validates actual local persistence and owner checks. Neither establishes live Supabase behavior or production readiness.
