# M03 engineering report

## A. Implementation summary

M03 centralizes typed configuration, secret boundaries and CLI diagnostics. API startup uses a validated snapshot and continues to support explicit injection. The API liveness and version contracts are unchanged.

## B. Files changed

apps/config.py owns loading and cross-section validation. apps/config_sections.py owns section types and budget mapping. apps/config_diagnostics.py provides redaction and readiness. apps/cli/main.py and apps/api/main.py integrate the snapshot. Compose opts into binding inside its container while publishing to host loopback. The environment template, tests, ADRs, setup, security and roadmap documents were updated. python-dotenv is declared directly at the version already in the dependency lock.

## C. Architecture

A single frozen Pydantic Settings tree holds application, database, Supabase, AI, research, verification, workflow, storage, security, logging, budget and feature settings. It does not construct provider clients. Unit tests use an isolated directory and environment.

## D. Environment variables

See the complete [.env.example](../../../.env.example) and [configuration contracts](configuration-contracts.md). Credentials and URLs remain backend-only.

## E. Supabase Session Pooler

The normalized connection scheme is postgresql+psycopg. Hosted session pooling uses port 5432 with TLS. Configuration keeps the exact URL authority, percent-encoded credentials and query, and checks agreement between URL sslmode and DB_SSL_MODE. For hostname and CA validation use verify-full. Loopback development can select local database mode.

## F. Precedence and validation

Trusted explicit profile/overrides outrank process environment, selected dotenv and defaults. Testing ignores ambient credentials. Structural, capability and deployment checks reject invalid settings at startup. Optional capabilities default off. Proposed research limits map into the M02 budget with Decimal USD and a bounded per-run override.

## G. Secret controls

Protected strings and structured redaction prevent routine display of credentials. Fixed error guidance and allowlisted setting groups avoid leaking invalid inputs. Secrets are not sent through HTTP diagnostics. The local dotenv was left unchanged. Existing pre-commit hooks run Ruff, and CI owns Git history secret scanning.

## H. CLI usage

```sh
uv run hiring-intelligence config validate
uv run hiring-intelligence config show
uv run hiring-intelligence config doctor
```

## I. Verification

| Check | Result |
| --- | --- |
| M01/M02 baseline | 49 passed before changes |
| Locked uv sync | Passed with the existing locked dependency versions |
| Pytest | 70 passed, including baseline tests. One existing Starlette HTTPX deprecation warning |
| Ruff lint and formatting | Passed |
| mypy apps sdk tests | Passed across 43 files |
| Config commands | Passed synthetic tests and local config validate |
| Compose config and startup smoke | Passed. API health/version responded and the stack was stopped |
| Gitleaks directory scan | No leaks in Git-visible files |
| Hosted CI and provider connectivity | Unverified |

## J. Decisions and trade-offs

[ADR-017](../../adr/017-central-configuration.md) selects frozen per-startup snapshots. Changes require reconstructing the snapshot. [ADR-018](../../adr/018-configuration-secrets.md) selects environment-backed secret loading. Secret wrappers reduce accidental disclosure and do not encrypt local files or process memory.

## K. Limitations

Provider settings describe future integrations. No database engines, migrations, AI or research clients, storage buckets, workers, logging pipeline or authentication controls were initialized. Settings for upload limits, retention, CORS and proxy/deployment policy do not claim those controls are operational.

## L. Acceptance

See [acceptance criteria](acceptance-criteria.md). Tests require no provider credentials or network probe.

## M. Module status

M03 complete. M04 and later remain unstarted.

## N. M04 readiness

M04 can inject database and private Storage settings, obtain the protected Psycopg URL at the adapter boundary and use the existing Supabase CLI migration directory. Database engine, repository, connectivity and policy tests are owned by M04.
