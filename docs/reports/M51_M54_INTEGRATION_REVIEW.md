# M51–M54 integration review

| Module | Delivered | Open acceptance |
| --- | --- | --- |
| M51 | Versioned gold runner, four test groups and 20 passed synthetic cases | Live models, retrieval evaluation and representative datasets |
| M52 | Measured skill-ranking optimization with identical output | Production-shaped latency and live provider costs |
| M53 | CI, local API, frontend and worker container rehearsal, and disposable restore | Hosted staging, external CI execution and operator-approved deployment |
| M54 | M01–M54 reconciliation, release evidence and a fail-closed gate | Production acceptance |

No hosted services, release tags or remote environments were changed. No schema migration was added in this milestone.

## Validation results

| Command or check | Result |
| --- | --- |
| `uv sync --locked` and `pnpm install --frozen-lockfile` | Exit 0. |
| `ruff check .` and `ruff format --check .` | Exit 0. |
| `mypy --explicit-package-bases apps sdk database engines providers tests scripts evaluations` | Exit 0 across 216 Python source files. |
| `python -m evaluations.run_release_evaluation` | Exit 0. All 20 gold cases passed. |
| `python -m evaluations.benchmark_ranking` | Exit 0. Identical ranking on every trial. See the [performance report](PERFORMANCE_OPTIMIZATION_REPORT.md). |
| `python scripts/test_m04_database.py --restore` | Exit 0. 249 tests passed with the existing Starlette test-client warning. Eleven migrations, privileges, fixture row counts and a disposable restore passed. |
| Web typecheck, ESLint and Vitest | Exit 0. Three component and client tests passed. |
| Chromium Playwright and Next.js production build | Exit 0. Two browser fixtures passed. |
| `docker compose --profile web --profile worker config --quiet` | Exit 0. |
| `python scripts/smoke_release.py` | Exit 0 after fixing Docker build inputs and container listeners. Both images built and responded on ephemeral loopback ports. |
| `uv build --wheel` | Exit 0. Local wheel built. |
| pnpm audit and pip-audit | Exit 0. No known advisories in the audited dependency sets. |
| Scoped secret-pattern scan | Exit 1, meaning no matches. Environment files and generated directories were excluded. |
| `python scripts/check_release_gates.py --require-ready` | Expected exit 2. Production is blocked. |

The CI and manual rehearsal workflows were added or updated in the repository. GitHub Actions was not invoked externally. No release tag, image publication or deployment was performed.

The follow-up [disposable retrieval benchmark](FINAL_RETRIEVAL_BENCHMARK.md) passed with 249 database tests and preserved owner isolation in both retrieval modes.

The worker container rehearsal passed after applying all eleven migrations and running 249 tests and a disposable restore. The API rejected an unauthenticated submission, returned HTTP 202 for the authorized fixture, persisted the expected result of 22 and reported the worker healthy at `/ready`. The release workflow now builds the worker image and runs this check with disposable PostgreSQL.
