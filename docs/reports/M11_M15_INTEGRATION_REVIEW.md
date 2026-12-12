# M11–M15 integration review

## Scope and individual acceptance

| Module | Delivered | Verification and limits |
| --- | --- | --- |
| M11 | Versioned department hierarchy, deterministic role and seniority classification, source grades, ambiguity and evidence-linked results | Local taxonomy and worker gates passed. Skills-only and organization-specific grading remain open. |
| M12 | Shared search contracts, bounded gateway and fixed Brave/Tavily endpoints | Both adapters exercised with synthetic requests. Live quota, quality, entitlement, data retention and account-specific terms remain unverified. |
| M13 | Approved-host HTTPS retrieval, bounded bodies, visible sections, scoped links, selected metadata and source provenance | Local policy and extraction tests passed. No public source was fetched during the acceptance run. Generic PDF web retrieval and JavaScript rendering remain outside this baseline. |
| M14 | Private Storage adapter integration, checksums, timed parser process, document locators and supported format reporting | Private storage modeled by test doubles in the combined test. Existing Storage adapter has isolated transport coverage. Live bucket setup and deployment remain unverified. OCR and Windows hard memory quotas remain open. |
| M15 | Scoped assessment, permission, freshness, duplicate and explicit contradiction handling, persisted claims and observations | Synthetic and PostgreSQL tests passed. Automatic semantic contradiction detection and cross-domain ownership clustering remain open. |

The integrated baseline runs locally. Full milestone acceptance remains open for the live integrations and coverage identified above. M16 has not started. The hosted database and running service were not changed.

## Architecture, repository and persistence

- Classification rules and versioned taxonomy live in `sdk/jobs/classification.py`.
- Search, parsing, and assessment contracts live in `sdk/research`, `sdk/storage/processing.py` and `sdk/evidence`. HTTP adapters live in `providers/search` and `providers/research`.
- `engines/research/service.py` runs the four bounded objectives. `apps/workflow_service.py` registers the handler with the existing PostgreSQL worker. `apps/document_parser.py` is a fixed child process.
- `apps/research_api.py` and `apps/research_cli.py` expose token-gated operator and local CLI entry points. Source observations and workflow outcomes commit together under a current lease.
- Existing M04 private document and evidence tables plus M05 workflow state store results. A typed internal subject ID identifies the request. There is no new SQL migration or vector table.

See [ADR-027](../adr/027-bounded-research-objectives.md), [research architecture and sequence](../architecture/research-architecture.md), [document architecture](../architecture/document-processing-architecture.md), and [evidence architecture](../architecture/evidence-architecture.md).

## Search and parser feasibility

Brave and Tavily were selected because documented REST endpoints fit the existing HTTP client and configuration. Exa was reviewed and remains unimplemented. Live search and approved outbound content are off by default. Search hits remain discovery-only and provider excerpts do not become evidence. See the [provider matrix and primary sources](../research/search-provider-feasibility-report.md).

| Parser | Capability | Limits |
| --- | --- | --- |
| pypdf, BSD-3-Clause | Extract PDF text and page locators | Encrypted or invalid PDFs rejected. Scanned pages have no extracted text without OCR. |
| Python ZIP/XML standard library | DOCX paragraphs and table cells | Compressed/uncompressed sizes, member count and active embedded data bounded. Macros, encrypted archives and markup declarations rejected. |
| Python UTF-8, JSON and CSV standard libraries | TXT, Markdown, JSON and CSV with locators | Markdown and CSV cells remain inert. Text output has a fixed overall cap. |

The PDF dependency is locked. The parser child receives a minimal environment and has a hard process timeout. The Linux child has an address-space ceiling. Windows retains byte, page and time limits. Reports carry hashes and locators without repeating private document text. Private bucket metadata, owner-scoped keys, and hash verification protect document reads.

## API and CLI

| Path | Methods | Purpose |
| --- | --- | --- |
| `/v1/jobs/{job_id}/classify`, `/v1/jobs/{job_id}/classification` | POST, GET | Queue classification and read the latest result |
| `/v1/research/runs` and `/{run_id}`, `/{run_id}/result`, `/{run_id}/cancel` | POST, GET, GET, POST | Submit, progress, typed result, cancellation |
| `/v1/documents`, `/v1/documents/{document_id}` | POST, GET | Bounded private upload with idempotency, owner-scoped asset metadata and `/status` progress |
| `/v1/evidence/{evidence_id}` | GET | Read an evidence observation in module scope |
| `/v1/evidence/claims/{claim_id}`, `/v1/evidence/claims/{claim_id}/assessment` | GET | Paged claim records and current assessment |
| `/v1/providers/search/capabilities` | GET | Provider capability and fixture status |

Use a migrated local backend database. Set `DATABASE_URL`, `WORKER_ENABLED=true` and a backend-only `WORKFLOW_ADMIN_TOKEN` of at least 32 characters. Enable only the needed flags documented in the environment template. For company research use `FEATURE_COMPANY_RESEARCH`. External access also requires `SECURITY_ALLOW_EXTERNAL_PROVIDERS` and the corresponding provider or web settings. Document upload requires `FEATURE_DOCUMENT_PROCESSING`, Storage configuration and a private bucket.

```sh
uv sync --locked
uv run hiring-intelligence-api
uv run python -m apps.worker
```

Run the last two commands in separate terminals.

```sh
uv run hiring-intelligence jobs classify JOB_ID
uv run hiring-intelligence research company COMPANY_ID
uv run hiring-intelligence research status RUN_ID
uv run hiring-intelligence research result RUN_ID
uv run hiring-intelligence documents process notes.txt
uv run hiring-intelligence evidence assess CLAIM_ID
uv run hiring-intelligence providers search doctor
```

SDK example `classify(JobPosting(title="SOC Analyst L1", first_observed_at=now))` produces a versioned role result and preserves the L1 grade. To assess immutable observations, call `assess(claim, records, now)` with a timezone-aware timestamp.

## Budgets, security and privacy

Reserve bounded search iterations and worst-case retrieval redirects before external access. The web resolver uses pinned public destinations, hostname-verified TLS and same-host redirects. Contextual host approval is required independently from search rank. Classification and evidence results abstain when data is weak or contradictory. Historical observations remain queryable. Document content can carry malicious instructions, but is never executed or handed to a model. The modules preserve draft-only communication and do not implement contacts or sending.

Candidate order is provider order with URL deduplication and domain filters. Reports record search requests, retrieved bytes, document and page counts, and elapsed processing time. Retrieval request accounting conservatively charges the approved redirect ceiling. Cost and per-provider quotas need authorized live measurement. The assessment's independence count is based on distinct hosts after matching content hashes and canonical URLs, and does not establish independent corporate ownership. Page parsing preserves selected structured metadata; broad cross-page semantic conflict resolution is still open.

## Validation and evaluation

The [synthetic fixture manifest](../../evaluations/fixtures/m1115_research.json) includes eight executable classification cases and inventories the search, content, document and evidence scenarios. Targeted module tests exercise those paths with synthetic documents and mocked provider responses. The PostgreSQL integration exercises the real API, queue, worker claim and completion, classification lookup, claim assessment and a private document path through a storage double. The company path uses a fixture for approved HTTP extraction and verifies that observations persist. Old workflow fencing and migrations run in the same suite.

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy apps sdk database engines providers tests scripts/test_m04_database.py
uv run python scripts/test_m04_database.py
docker compose config --quiet
```


### Observed results

- Disposable PostgreSQL suite: **190 passed** in **21.11 seconds**, with one existing Starlette test-client deprecation warning. All seven existing migrations, the queue cutover fixture and private database privilege checks ran against the disposable instance.
- The combined test exercised all four objectives through the FastAPI and PostgreSQL workflow path. Test doubles replaced private object storage and company source retrieval. The document parser ran in its actual subprocess.
- The synthetic contract suite exercised eight labeled role scenarios. Targeted tests exercised both provider adapters, malformed HTML, restricted destination policy, PDF/DOCX locators, parser limits, evidence freshness, scoped contradictions, content deduplication and abstention.
- Ruff, formatting checks, strict mypy, the offline lock check, wheel packaging and Compose configuration passed. The offline CLI smoke returned a document locator and search capability report without contacting providers.

Full acceptance and M16 readiness remain open until live provider and private-bucket checks and the explicitly listed coverage gaps are addressed. A failed metadata commit after object upload can require private Storage reconciliation. Hosted infrastructure requires explicit configuration and deployment approval.
