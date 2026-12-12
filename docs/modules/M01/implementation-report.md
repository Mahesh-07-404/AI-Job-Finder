# M01 implementation report

Historical record. See [ADR-025](../../adr/025-postgres-work-queue.md) for the current workflow architecture.


> The initial implementation and checks below are historical. [The Supabase update](supabase-update-report.md) supersedes the standalone PostgreSQL and Alembic decisions and records the current verification.

## A. Implementation summary

M01 is complete locally. It establishes an independent modular monolith workspace, executable FastAPI and Typer entry points, shared validated settings, a static Next.js identification page, a development Compose stack and reproducible quality checks. The supplied M01 brief governed implementation. The master Word document was read as the architecture and roadmap reference.

## B. Repository structure

Executable code lives in apps/api, apps/cli and apps/web. The Python wheel includes apps and sdk. The worker, domain SDKs, engines, agents, providers, persistence and evaluation directories document the ownership of later modules. Tests live under tests/unit and tests/integration with reserved contract, security and end-to-end directories.

## C. Important files

| Files | Purpose |
| --- | --- |
| apps/api/main.py, apps/config.py | API factory, lifecycle, typed system routes, sanitized errors and environment settings |
| apps/cli/main.py | Version and required/optional local diagnostics |
| apps/web/app, apps/web/package.json | Static page and standalone web workspace |
| pyproject.toml, uv.lock, pnpm-workspace.yaml, pnpm-lock.yaml | Python packaging and locked workspaces |
| compose.yaml, infrastructure/docker/api.Dockerfile | Reproducible development stack and unprivileged API image |
| .github/workflows/ci.yaml, .pre-commit-config.yaml, Makefile | Repeatable quality, build and secret checks |
| docs/architecture, docs/adr, docs/security, docs/research, docs/roadmap | Design, security, research backlog and module gates |
| README.md, AGENTS.md, CLAUDE.md | Startup and contributor instructions |

## D. Architecture decisions

The [HLD](../../architecture/HLD.md) and ten ADRs document the modular monolith, SDK and adapter ownership, deterministic policy, evidence and privacy rules. A shared codebase trades independent service releases for simpler deployment. Lockfiles coordinate two language toolchains. An API-only ingress bridge supplies host loopback, while PostgreSQL and Redis stay on an internal network. Version comes from installed package metadata. Doctor reports optional configuration and Docker CLI presence without network probes.

The [draft-only decision](../../adr/007-draft-only.md) supersedes the blueprint's email provider, mailbox access, approval-to-send and send provisions. M41 now depends on draft generation in M40. The corrected gates also cover manual tracking and AI/research provider settings.

## E. Dependency report

| Layer | Verified versions and role |
| --- | --- |
| Python runtime | Python 3.12.10, uv 0.13.13, FastAPI 0.166.0, Pydantic 2.14.4, Pydantic Settings 2.16.4, Uvicorn 0.56.0 and Typer 0.29.3 |
| Python development | Ruff 0.17.6, mypy 2.4.1, pytest 9.2.0, pre-commit 4.7.0 and HTTPX 0.29.0 for endpoint tests |
| Web | Node 22.22.1, pnpm 11.25.0, Next.js 16.5.1, React/React DOM 19.3.1, TypeScript 5.9.3, ESLint 9.39.5, Tailwind 4.3.5 |
| Containers | Docker 29.4.0, Compose 5.1.2, PostgreSQL 17.10 Alpine, Redis 8.6.3 Alpine, Gitleaks 8.28.0 |

These versions resolved and built on the local Windows host and the Linux API container. See [feasibility](../../research/feasibility-backlog.md) for the resource estimate and license considerations. SQLAlchemy, Alembic, Celery, UI component tooling, provider runtimes, LangGraph and pgvector are deferred.

## F. Test results

| Command or check | Result |
| --- | --- |
| `python -m uv sync` and `python -m uv sync --locked` | Fresh environment installed, lock accepted |
| `python -m uv run ruff check .` and `ruff format --check .` via uv | Passed after fixing long lines |
| `python -m uv run mypy apps sdk tests` | Passed after correcting exception handler and test annotations |
| `python -m uv run pytest` | 8 passed, 0 failed, 1 upstream Starlette HTTPX deprecation warning |
| `python -m uv build` | Wheel and source distribution built |
| `uv run pre-commit validate-config` and hooks on Python files | Config and both hooks passed |
| Host API and installed CLI smoke | Both HTTP endpoints and help, version and doctor passed |
| `pnpm install --frozen-lockfile`, web typecheck, lint and build | Passed. Fixed initial PostCSS lint warning and ran checks again |
| Local production web server | HTTP 200 and project heading verified |
| `pnpm audit --prod` | No known vulnerabilities reported by the registry |
| `docker compose config --quiet`, `docker compose up --build --wait --wait-timeout 120` | Passed. The first startup exposed an internal-network-only port publication issue, resolved by adding the API ingress bridge |
| Host requests to Compose API, PostgreSQL query and Redis ping | Both API endpoints responded, PostgreSQL returned 1, Redis returned PONG |
| Container and network inspection | Three healthy containers, loopback-only API port, no PostgreSQL/Redis port bindings, internal backing network |
| Gitleaks directory scan with ignored files excluded | No leaks found |
| Hosted GitHub Actions | Unverified locally. Workflow created in the repository and no remote push performed |

## G. Security review

The API and web bind locally by default. The API Docker process runs unprivileged. Data services use the isolated backend network. Browser cross-origin access receives no CORS grant. Settings and diagnostics exclude credential values, HTTP errors use fixed descriptions, dotenv files are ignored and no runtime provider or communication connections are configured. The [threat model](../../security/threat-model.md) defines later access controls, egress, parsing isolation, prompt-injection resistance, provenance and retention work.

## H. Known limitations

Doctor does not test backing service connectivity. M01 liveness checks the API process only. The local test client emits an upstream deprecation warning. ESLint 9 is marked deprecated by npm and was chosen for compatibility with the installed Next.js ESLint preset. Hosted CI and non-Windows native host workflows were not run. Authentication, repositories, worker runtime, AI and research, validation, drafting, tracking and production deployment are later work.

## I. Acceptance criteria

| Requirement | Status |
| --- | --- |
| Maintainable repository structure | Pass |
| Locked dependencies install | Pass |
| API startup and health/version | Pass |
| CLI help, version and doctor | Pass |
| Configuration validation and redaction | Pass |
| Frontend workspace, build and startup | Pass |
| Compose config and running service checks | Pass |
| Implemented tests | Pass |
| Python and web lint and Python formatting | Pass |
| Python and web static type checks | Pass |
| Architecture documentation and ten ADRs | Pass |
| Security baseline and threat model | Pass |
| All 54 modules tracked with dependencies, gates and status | Pass |
| Draft-only policy consistent | Pass |
| No real credentials in source | Pass |
| M02–M54 statuses reflect no implementation | Pass |
| Hosted CI execution | Unverified locally |

## J. Developer startup

Run these from the repository root. The API and web commands run in separate terminals.

```sh
uv sync --locked
uv run hiring-intelligence --help
uv run hiring-intelligence version
uv run hiring-intelligence doctor
uv run hiring-intelligence-api
```

```sh
pnpm install --frozen-lockfile
pnpm --filter @hiring-intelligence/web dev
```

For the containerized API, free port 8000 and run the following with Docker Desktop or Docker Engine active.

```sh
docker compose config --quiet
docker compose up --build --wait
docker compose ps
docker compose logs api postgres redis
docker compose down
```

## K. Module status

M01 complete. M02–M54 not started. No remote push, deployment or package publication took place.

## L. M02 readiness

M02 can use the reserved sdk/core namespace, the framework boundary, the blueprint entity model and the locked Python toolchain. Authorize M02 separately and review schema versioning, typed errors and evidence/run interfaces before implementing contracts. The M02 gate is passing unit tests for those typed models, interfaces and errors.
