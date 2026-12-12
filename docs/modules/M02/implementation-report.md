# M02 engineering report

## A. Implementation summary

M02 establishes the typed, offline domain SDK. It centralizes domain invariants, evidence provenance, provider and repository boundaries, safe error details, expected results, execution context, policy contracts and events. The existing M01 application and frontend remain on their original entry points.

## B. Repository changes

Added runtime code under sdk/core, a wheel typing marker at sdk/py.typed, synthetic unit and contract tests, SDK examples and seven module documents. Added ADRs 012 through 016 and updated the module tracker, changelog, README and planned database driver and endpoint in the architecture documentation. No dependencies were added.

## C. Package structure

```text
sdk/
  py.typed
  core/
    __init__.py, version.py, validation.py, enums.py
    context.py, errors.py, results.py, events.py, policies.py
    models/
      base.py, jobs.py, companies.py, recruitment.py, evidence.py
      verification.py, research.py, reports.py, profiles.py
      outreach.py, applications.py
    interfaces/
      metadata.py, providers.py, repositories.py, ai.py, workflows.py
```

## D. Domain models

Jobs distinguish external source IDs from internal UUIDs and preserve nullable facts. Company candidates remain possible or unknown until evidence supports confirmation. Recruitment routes distinguish published professional channels from official application forms. Evidence records preserve citation, permissions, scope and contradictions. Verification carries separate provenance, ownership, relevance, freshness and technical deliverability. Research models carry costs as Decimal, budgets and typed outcomes. Reports use recruitment_routes and support fallback and partial results. Profile, draft and manual tracking models keep user data narrowly scoped. [Model inventory](domain-models.md)

## E. Provider and repository interfaces

Async ports cover job sources, search, retrieval, employer resolution, recruitment route research, deliverability, model generation, embeddings, workflows and document storage. Repository ports cover jobs, companies, routes, evidence, verification, research runs, reports, drafts and applications. Evidence storage has provider identity and capability metadata. Repositories do not expose persistence infrastructure. [Port inventory and semantics](provider-contracts.md)

## F. Public SDK examples

Import JobInput, ResearchBudget, ExecutionContext and HiringIntelligenceReport from sdk.core. Import concrete ports from sdk.core.interfaces and use Pydantic TypeAdapter for results and events. The examples were executed locally. [Usage examples](../../sdk/usage-examples.md)

## G. Decisions and trade-offs

| ADR | Decision |
| --- | --- |
| [012](../../adr/012-core-domain-models.md) | Immutable Pydantic snapshots and offline validation |
| [013](../../adr/013-async-provider-ports.md) | Async structural ports and a concrete schema for model responses |
| [014](../../adr/014-sdk-result-errors.md) | Discriminated expected outcomes and fixed safe errors |
| [015](../../adr/015-evidence-verification-contracts.md) | Independent verification dimensions and evidence gates |
| [016](../../adr/016-core-schema-versioning.md) | SDK 0.1.0, domain and provider schemas 1.0, and event version 1 |

Frozen objects require revalidated reconstruction for edits. Strict readers need a coordinated version or projection for newly emitted fields. M02 enforces structural evidence constraints while later modules establish source authority and validate the referenced facts.

## H. Validation results

| Check | Result |
| --- | --- |
| M01 pre-implementation gate | 12 existing tests passed, locked uv sync and Compose configuration passed |
| Ruff and formatting | Passed |
| Mypy apps sdk tests | Passed for 39 files |
| Full Pytest suite | 49 passed, including all 12 M01 tests. One existing Starlette HTTPX deprecation warning |
| uv build and offline build | Source distribution and wheel built. SDK imports from wheel, includes typing marker and loads without infrastructure libraries |
| SDK examples and JSON Schema | Example snippets ran. Result and event tests validate round trips and all 14 discriminator names |
| Frontend locked install, lint, TypeScript and build | Passed |
| Compose config, rebuild, liveness, version, SDK import and Redis | Passed, followed by local teardown |
| Gitleaks directory scan | No leaks found in Git-visible files |
| Hosted CI | Unverified locally |

An initial structured-model test exposed generic type erasure during Pydantic revalidation. Supplying a concrete response model type fixed the failure before the full rerun.

## I. Security and privacy

Model validation is deterministic and performs no I/O. Report emails require explicit publication and matching provenance and ownership evidence. Same-vacancy scope is required for confirmed hiring claims. Failed or partial research and unknown verification remain explicit. Errors permit only safe codes, fixed messages and allowlisted metadata. No contract represents sending, inbox access or scheduled delivery. Manual status changes require a user UUID and do not arise from draft export.

## J. Limitations

Network-level URL checks, evidence dereferencing and collection, external providers, model calls, secrets, database repositories and schemas, operational policy enforcement, workflows and durable event publication remain deferred. No Supabase database was accessed. Supabase remains the database architecture, with SQLAlchemy and Psycopg 3 behind M04 ports and migrations through Supabase CLI. Hosted CI execution was outside the local verification.

## K. Acceptance status

| Requirement | Status |
| --- | --- |
| Review M01 baseline and preserve infrastructure decisions | Pass |
| Public SDK imports, typed packaging and shared domain models | Pass |
| Provider and repository interfaces | Pass |
| Evidence contracts and separate verification dimensions | Pass |
| Budget, context, research and versioned event contracts | Pass |
| Safe exceptions, explicit partial/not-found/failure and canonical report fields | Pass |
| Draft-only and manual application contracts | Pass |
| Unit, contract and M01 regression tests | Pass |
| Lint, formatting, static typing and builds | Pass |
| Documentation, ADRs and tracker | Pass |
| No required live access or later module implementation | Pass |
| Hosted CI | Unverified |

## L. Module status

M02 is complete. M03 through M54 remain not started.

## M. M03 readiness

M03 can use the stable SDK error detail, correlation UUID and context boundaries for sanitized configuration failures. Its scope should cover configuration provenance, secret isolation and tests, without adding credentials to the shared execution context. M03 was not started.
