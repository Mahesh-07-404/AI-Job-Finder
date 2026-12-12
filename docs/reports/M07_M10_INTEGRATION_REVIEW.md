# M07–M10 integration review

## Implementation and status

| Module | Delivered | Acceptance status |
| --- | --- | --- |
| M07 | Offline source registry, input routing, canonical URLs, identifier extraction and separate access decisions | Passed local resolver and security fixtures. Additional platform ID patterns remain unsupported. |
| M08 | Greenhouse, Lever and Ashby adapters, approved HTML, JSON-LD and pasted intake, bounded retrieval, quality and field evidence | Passed synthetic provider and transport checks. Live vendor availability and quotas remain unverified. |
| M09 | Canonical JobPosting, titles, explicit locations and eligibility, skills, experience, decimal salary, lifecycle and versioned persistence | Passed synthetic and disposable PostgreSQL checks for implemented rules. Broader salary formats and evidence-based cross-source duplicate resolution remain open. |
| M10 | First-party vacancy and company association, exact-name candidates, official domain and careers support, ambiguity and agency abstention, transactional persistence | Passed synthetic and disposable PostgreSQL checks for first-party confirmation. Broad company discovery, registry integrations and live parent or agency discovery remain open. |

The baseline is verified locally. Full milestone acceptance remains open for the coverage gaps above. Hosted M07–M10 deployment and M11 readiness are not claimed. The existing Supabase service was left running with its prior release.

## Code layout and data contracts

- `sdk/jobs/` contains the resolver, extraction, normalizer and report contract. `sdk/company/` contains evidence-gated organization resolution.
- `providers/jobs/public_ats.py` permits bounded reads at documented provider endpoints. `engines/job_intelligence/pipeline.py` composes extraction, normalization and evidence.
- `apps/job_api.py` and `apps/job_cli.py` expose the operator surface. `apps/workflow_service.py` explicitly registers `analyze_job` with the existing PostgreSQL worker.
- `database/job_intelligence.py` persists normalized observations, their evidence and the final report inside the lease-fenced completion transaction. Existing M04 tables and the M05 queue suffice. No new migration was added.
- `Extraction` preserves a field map, field locators, source URL, content hash, original observation time, quality and limitations. `JobIntelligenceReport` includes the canonical job when available, company outcome, source, evidence and limitations. The job version retains original and normalized titles, explicit geography, skills, compensation and status.

[Architecture and sequence diagram](../architecture/job-intelligence-architecture.md) · [Provider capability and feasibility matrix](../research/job-source-feasibility-report.md) · [Normalization rules](../modules/M09/normalization-rules.md) · [Company evidence rules](../modules/M10/domain-evidence-policy.md)

## API and CLI

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/v1/jobs/analyze` | Validate and enqueue with an idempotency key |
| GET | `/v1/jobs/analysis/{run_id}` | Progress |
| GET | `/v1/jobs/analysis/{run_id}/result` | Completed or partial typed result |
| POST | `/v1/jobs/analysis/{run_id}/cancel` | Cancel via the existing workflow |
| GET | `/v1/jobs`, `/v1/jobs/{job_id}` | Paginated job list and job details |
| GET | `/v1/companies`, `/v1/companies/{company_id}` | Paginated company list and company details |
| GET | `/v1/job-sources/capabilities` | Public capability metadata |

Use a migrated development database. Set `DATABASE_URL`, `WORKER_ENABLED=true`, `FEATURE_JOB_ANALYSIS=true`, `FEATURE_COMPANY_RESOLUTION=true` and a backend-only `WORKFLOW_ADMIN_TOKEN` of at least 32 characters. Live retrieval additionally requires `SECURITY_ALLOW_EXTERNAL_PROVIDERS=true`. Only exact approved first-party hosts belong in the JSON array `JOB_APPROVED_CAREERS_HOSTS`.

```sh
uv sync --locked
uv run hiring-intelligence-api
uv run python -m apps.worker
```

Run the API and worker in separate terminals.

```sh
uv run hiring-intelligence jobs sources
uv run hiring-intelligence jobs resolve "https://job-boards.greenhouse.io/example/jobs/123"
uv run hiring-intelligence jobs analyze-text --file job-description.txt --key local-evaluation
uv run hiring-intelligence jobs result RUN_ID
uv run hiring-intelligence jobs list
uv run hiring-intelligence companies show COMPANY_ID
```

For an offline SDK test, instantiate `AnalysisInput(description="Title: Engineer")`, pass the input to `resolve`, then call `extract(input, reference)` and `normalize(reference, extracted)`.

## Security and budget review

Recognizing a host does not grant permission to retrieve from it. Retrieval has fixed API destinations or operator-approved first-party hosts, public DNS results, destination pinning, TLS hostname verification, same-host redirect limits, no environment proxies, body and content-type checks, and a shared worker semaphore. Budget is conservatively reserved for the worst allowed redirect chain. Structured parsing treats page content as data. The app does not execute source scripts or use model instructions. No contact discovery, email enumeration or delivery is implemented. One development operator boundary protects stored results. The evidence store persists observations and status independently of whether the text is displayed in normalized fields.

Remaining limitations include legal suitability of individual first-party hosts, production authentication, production request throttling, vendor quota characterization, live end-to-end provider runs, and wider evidence coverage for cross-site employers and relationships. Caching defaults off. If enabled, the bounded process-local cache stores selected public facts with their original observation time.

## Evaluation

The [20-scenario fixture](../../evaluations/fixtures/job_intelligence_m0710.json) covers recognition, extraction, observation completeness, normalization, exact-repeat identification, unsafe input rejection, company/domain decisions and abstention. Each case asserts expected facts or an expected refusal to make a claim. These are synthetic checks and do not estimate production accuracy, real-provider latency, or false-match rates at scale.

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy apps sdk database engines providers tests scripts/test_m04_database.py
uv run python scripts/test_m04_database.py
docker compose config --quiet
```


## Observed validation

- Foundation before queue integration: 125 tests passed on disposable PostgreSQL, including previous module coverage and the resolver, extraction and normalization checks available at that point.
- Final disposable PostgreSQL run: 156 tests passed. The new queue tests exercised API submission, idempotency conflict, cancellation, progress, worker completion, evidence, stable duplicate IDs, distinct potential matches, first-party company persistence, transient retry, stale lease rejection and transaction rollback. Existing PostgreSQL migration and role fixtures ran in the same test harness.
- Synthetic dataset: 20 of 20 scenarios passed in 1.16 seconds of pytest wall time. The agency, ambiguous-name, conflicting-domain and missing-employer cases all abstained from selecting an employer. No extra claims were checked outside the labeled expectations.
- The CLI resolved the fictional Greenhouse URL to posting ID 123 and removed the tracking query. Ruff checks and formatting, strict mypy, locked dependency resolution, wheel build, and the Compose configuration check passed. The suite emitted the existing Starlette test-client deprecation warning.

M07 and M09 meet the documented local gates for supported formats. M08 adapter availability requires an authorized live verification run if needed. M10 has a verified first-party path, and broader registry and relationship discovery remain open. The combined milestone can support continued local validation, with M11 still unopened.
