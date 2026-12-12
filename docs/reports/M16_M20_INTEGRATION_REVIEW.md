# M16–M20 integration review

## Scope and module acceptance

| Module | Implemented and verified locally | Open acceptance work |
| --- | --- | --- |
| M16 | Company and vacancy candidates, conservative matching, evidence-qualified manual canonical links, rejection and reversal history | Broader matching for other entity types and production entity-resolution quality |
| M17 | Owner-scoped private document indexing, pgvector cosine, PostgreSQL FTS, hybrid rank fusion, source locators, unchanged-index reuse, explicit reindex, retention filtering and delete cascade | Live Ollama and hosted pgvector, multilingual and large-corpus evaluation, public-source indexing and physical TTL purge |
| M18 | Scoped company profiles, careers provenance, documented departments and relationships, evidence-backed structured facts, explicit information gaps, optional approved-source research | Broader authorized source coverage and fact extraction |
| M19 | Evidence-gated responsibility assessments for existing published URL routes | Live first-party evidence coverage and geographic scope validation |
| M20 | Independent eligible-route scoring, configurable weights, factors, gaps and explanations | Broader calibrated evaluation and live subject coverage |

The baseline is verified on disposable PostgreSQL. Full milestone acceptance is open for the coverage listed above. M21 and M22 remain separate. Hosted Supabase and the prior service were not changed.

## Repository and architecture

- `sdk/company/entity_resolution.py` compares scoped company and job candidates and validates immutable review events.
- `sdk/research/knowledge.py`, `database/knowledge.py` and the optional `providers/research/embeddings.py` adapter implement retrieval and indexing.
- `sdk/company/intelligence.py`, `responsibility.py` and `relevance.py` implement profiles, exact evidence gates and independent route scoring.
- `engines/research/hiring.py` dispatches the read-side objectives. `apps/workflow_service.py` explicitly registers and runs the existing bounded research task. Index publication and evidence writes commit with the existing lease fence. Workflow results retain citations and counts. The private document text and vectors stay in the owner-scoped index.
- `apps/hiring_api.py` and `apps/hiring_cli.py` expose the local operator interface. The combined hiring report includes job classification, a company profile, permitted route assessments, and optional private knowledge references.
- `20261211000100_hiring_knowledge.sql` adds the vector extension, immutable merge review table, owner-scoped private chunk table, FTS GIN and cosine HNSW indexes. The local test uses pinned pgvector PostgreSQL 17. If a target installed the vector extension outside `extensions`, reconcile that placement explicitly before applying the migration.

See [ADR-028](../adr/028-evidence-gated-hiring-intelligence.md), [entity architecture](../architecture/entity-resolution-architecture.md), [RAG architecture](../architecture/rag-architecture.md), and [hiring workflow diagram](../architecture/hiring-intelligence-architecture.md).

## Policy and security

- Canonical review links preserve source records. Confirmation requires fresh official binding evidence and a human decision. Conflicts, cycles and chains block promotion. Review snapshots preserve original candidates and reasons.
- Search results, private documents and retrieved chunks remain untrusted data. They do not establish an external claim or influence permissions or budgets. The application uses transaction-local owner filters, the private Storage adapter, hash checks, explicitly scoped indexes and prepared SQL.
- The default embedding is a lexical hash baseline. MiniLM through a fixed local Ollama endpoint is opt-in. Provider configurations use the existing configuration loader. No credential or private document is sent to a cloud embedding endpoint. See the [primary-source model comparison](../modules/M17/embedding-provider-evaluation.md).
- Recruitment evidence must establish the exact HTTPS route, recruitment purpose, employer and vacancy scope where claimed. The baseline assesses existing organizational URL routes. It excludes email destinations and individual targeting. Unsupported or contradictory routes receive no relevance score.
- Relevance weights total 100 and produce factor points. The score is an engineering policy score. M22 owns comparative ranking. Draft-only communication and manual application tracking remain policy.

## API and CLI inventory

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/v1/entities/resolve` | POST | Queue a company or job resolution |
| `/v1/entities/{id}/resolution` | GET | Latest resolution and active canonical association |
| `/v1/entities/reviews` | POST | Append a confirm, reject or reverse decision |
| `/v1/knowledge/index` | POST | Queue an owner-owned document by JSON `document_id` and optional `force` |
| `/v1/knowledge/indexing/{run_id}` | GET | Indexing progress |
| `/v1/knowledge/retrieve` | POST | Retrieve bounded lexical, semantic or hybrid chunks |
| `/v1/companies/{id}/intelligence` | POST, GET | Queue and read a company profile |
| `/v1/jobs/{id}/responsibility` | POST, GET | Queue and read responsibility assessments |
| `/v1/jobs/{id}/relevance` | POST, GET | Queue and read independent relevance scores |
| `/v1/jobs/{id}/intelligence` | POST | Queue combined job intelligence |

Use the existing research run status, result and cancellation endpoints for durable work. The local operator token is scoped to the development surface. Enable the needed `FEATURE_*` settings on the API and worker. Storage configuration is needed to index documents.

For a migrated local backend, use the following commands. Start the API and worker in separate terminals.

```sh
uv sync --locked
supabase start
supabase migration up --local
uv run hiring-intelligence-api
uv run python -m apps.worker
```

```sh
uv run hiring-intelligence entities resolve COMPANY_ID
uv run hiring-intelligence knowledge index DOCUMENT_ID
uv run hiring-intelligence knowledge index DOCUMENT_ID --force
uv run hiring-intelligence knowledge search "security operations" --mode hybrid
uv run hiring-intelligence knowledge benchmark
uv run hiring-intelligence companies research COMPANY_ID
uv run hiring-intelligence jobs responsibility JOB_ID
uv run hiring-intelligence jobs relevance JOB_ID
uv run hiring-intelligence jobs intelligence JOB_ID
uv run hiring-intelligence research result RUN_ID
```

CLI retrieval prints locators and metadata by default. SDK consumers can use `make_chunks` and `assemble` to build retrieval context and `assess_responsibility` followed by `relevance` for a route assessment.

## Evaluation and validation

- The packaged fictional retrieval benchmark observed five of five top-one hits and one of one negative abstentions in each mode. One offline run took 8.07 ms. This measures deterministic plumbing and basic overlap. Details and dataset are in the [benchmark report](../modules/M17/retrieval-benchmarks.md).
- The [entity and route fixture](../../evaluations/fixtures/m1620_policy.json) passed all nine cases, including wrong employer, wrong vacancy, stale support and unsupported recruitment purpose.
- The integration exercises API and worker fencing, RLS, actual PostgreSQL FTS and pgvector, live document-parser subprocess, mocked private Storage, index reuse and expiration policy, document-delete cascade, entity review and reversal, scoped company profile, and responsibility and relevance results. The tests retain synthetic evidence and no employee data.
- Disposable PostgreSQL run recorded **205 passed in 48.61 seconds** with one existing Starlette deprecation warning. The harness applied all eight migrations, the queue cutover fixture and runtime privilege checks. The package and development configuration checks use the commands below.

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy apps sdk database engines providers tests scripts/test_m04_database.py
uv run python scripts/test_m04_database.py
docker compose config --quiet
```

Hosted pgvector remains unverified. A loopback probe found no running Ollama service, so neural embedding validation remains open. Ruff, formatting, mypy, the lock and wheel checks, and Compose configuration passed. This milestone does not create a hiring relationship graph or publish an overall ranked contact list.
