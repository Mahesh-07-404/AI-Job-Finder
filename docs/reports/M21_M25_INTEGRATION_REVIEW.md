# M21–M25 integration review

## Module results

| Module | Locally implemented and exercised | Open coverage |
| --- | --- | --- |
| M21 | Owner-scoped PostgreSQL graph snapshots, vacancy-to-employer and route edges, documented organizational edges, evidence foreign keys and bounded traversal | Broader business-unit and recruitment-function graph shapes, hosted validation |
| M22 | Comparative ranking over M20 relevance, eligibility, canonical deduplication, mandated portal priority and a supported application fallback | Larger, varied employer-policy evaluation |
| M23 | Typed provider gateway and approved first-party HTML adapter, request budgeting and response-scope validation | Authorized live sources and employer-delegated agency adapters |
| M24 | Explicitly labeled mail links and text for organizational recruitment addresses, with independent purpose and provenance | Permitted non-HTML and agency sources, broader published-label coverage |
| M25 | Exact address and employer evidence, ownership history, stale/conflicting/unknown handling, deliverability kept separate | Live evidence freshness monitoring and broader authority types |

The baseline is implemented locally. Full milestone acceptance remains open. No hosted migrations, provider calls or production changes were made. M26 has not started.

## Architecture and persistence

The existing asyncio worker registers bounded research objectives for graph construction, ranking, discovery, ownership and the combined pipeline. Queue inputs contain only objective and internal IDs. Scope and budgets are resolved in the worker. Publication evidence, route upserts, immutable ownership observations and graph rows share the lease-fenced PostgreSQL completion transaction. Workflow snapshots keep decision and evidence references. The authorized route view is where currently eligible published addresses are returned.

New migration `20261211000200_recruitment_graph.sql` adds owner-scoped snapshots, nodes, edges and an evidence-link junction. It reuses the existing job, workflow, route, verification and evidence tables. The application revalidates current scope on ranked-route reads. PostgreSQL graph rows remain append-only; deployment requires the migration before enabling these features.

Repositories and SDKs are under `database/recruitment_graph.py`, `sdk/company/hiring_graph.py`, `sdk/company/route_ranking.py`, `sdk/contacts/`, and `engines/research/recruitment.py`. The official provider lives in `providers/research/public_contacts.py`. See [ADR-029](../adr/029-recruitment-graph-and-publication.md), [graph data relationships](../architecture/hiring-graph-architecture.md), and [pipeline sequence](../architecture/recruitment-contact-architecture.md).

## Policy, privacy and provider feasibility

- Only known first-party HTTPS sources on exact configured hosts can be retrieved. The existing network layer pins validated public addresses, keeps hostname-verified TLS, checks redirects and limits payload and time. The provider neither crawls sites nor queries broad databases.
- A published address must have a recognized organizational role mailbox, exact employer host and affirmative recruitment purpose. Hidden and unrelated text, individual addresses, different domains, mailbox parameters and guessed addresses are excluded.
- Each accepted observation keeps an immutable source URL, locator, content hash and retrieval time. A fresh evidence gate precedes ranking. Stale or conflicting ownership cannot establish an eligible address. No website text can route a tool or alter budgets.
- Existing first-party vacancy evidence, explicit route proof, and approved department records determine graph and ranking eligibility. Documented application portal requirements can take priority. Known application routes are used for fallback when their supporting evidence remains current.
- Providers reviewed include Hunter and Apollo, but no broad enrichment connector was installed. Rate limits, terms, usage coverage and deletion behavior for paid providers remain unverified. See the [official-source feasibility review](../modules/M23/provider-feasibility.md).
- No mailbox deliverability probe, address guessing or outbound communication is included. Draft-only communication and manual application tracking remain in force.

## API and CLI

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/v1/jobs/{job_id}/hiring-graph` | POST, GET | Queue a snapshot and read optionally depth-filtered graph |
| `/v1/jobs/{job_id}/recruitment/rank` | POST | Queue a ranking report |
| `/v1/jobs/{job_id}/recruitment/routes` | GET | Current ranked routes, with eligible published addresses |
| `/v1/jobs/{job_id}/recruitment/discover` | POST | Queue approved-source discovery |
| `/v1/jobs/{job_id}/recruitment/intelligence` | POST | Queue the combined workflow |
| `/v1/recruitment/runs/{run_id}` | GET | Recruitment workflow progress |
| `/v1/recruitment/routes/{route_id}/ownership` | POST, GET | Queue a durable ownership observation or read current assessment |
| `/v1/recruitment/routes/{route_id}/evidence` | GET | Scoped ownership evidence |
| `/v1/providers/contacts/capabilities` | GET | Provider capability inventory |

Use the existing research result and cancellation endpoints for durable runs. Enable the relevant opt-in flags on both API and worker. Set `WORKER_ENABLED=true` and a backend-only development operator token. Outbound discovery additionally requires `FEATURE_CONTACT_PROVIDERS=true`, `FEATURE_PUBLISHED_CONTACT_DISCOVERY=true`, `SECURITY_ALLOW_EXTERNAL_PROVIDERS=true` and a JSON array of exact allowed hosts in `CONTACT_APPROVED_HOSTS`. In the absence of approved source access, held evidence and official application fallback remain available.

```sh
uv sync --locked
supabase start
supabase migration up --local
uv run hiring-intelligence-api
uv run python -m apps.worker
```

Launch the API and worker in separate terminals.

```sh
uv run hiring-intelligence jobs graph JOB_ID
uv run hiring-intelligence jobs recruitment-rank JOB_ID
uv run hiring-intelligence jobs recruitment-discover JOB_ID
uv run hiring-intelligence recruitment ownership ROUTE_ID
uv run hiring-intelligence recruitment evidence ROUTE_ID
uv run hiring-intelligence providers contacts doctor
uv run hiring-intelligence research result RUN_ID
```

## Evaluation and checks

The [synthetic publication fixture](../../evaluations/fixtures/m2125_publications.json) has two positive and seven negative examples. All nine passed. This measures only the labeled synthetic patterns. The ranking fixture checks that a mandated portal beats a higher-scoring contact. The ownership fixture checks current, stale and conflicting observations and unchanged deliverability. Disposable PostgreSQL tests exercise the actual API, queue and worker with a fictional first-party transport response. They verify stored scoped ownership, route ranking, graph traversal and cross-owner protections.

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy apps sdk database engines providers tests scripts/test_m04_database.py
uv run python scripts/test_m04_database.py
docker compose config --quiet
```

### Observed results

- Disposable PostgreSQL with pgvector: **220 passed in 32.79 seconds**. All nine versioned migrations and existing runtime privilege checks passed. The suite emitted one existing Starlette test-client deprecation warning.
- The local CLI capability report, strict mypy, Ruff, formatting, dependency lock, wheel build and Compose validation passed.
- The full M01–M20 regression suite passed with the new workflows. The configuration loader preserves FEATURE_ prefixes while exposing bounded contact and graph settings.
