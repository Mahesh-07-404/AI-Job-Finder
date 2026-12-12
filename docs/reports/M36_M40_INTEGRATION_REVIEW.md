# M36–M40 integration review

| Module | Implemented baseline | Open acceptance |
| --- | --- | --- |
| M36 | Scheduled and manual discovery, preference filters, private opportunity results | Live board acceptance and broader coverage |
| M37 | Consent, owner-scoped profiles, locatable résumé skill proposals and deletion | Broader extraction and live private Storage |
| M38 | Exact skill overlap, declared experience summary, gap explanations and discovery ranking | Semantic matching, richer eligibility and larger evaluation |
| M39 | Opt-in in-app discovery alerts, deduplication and read state | Other lifecycle events and retention controls |
| M40 | Grounded deterministic templates and durable draft artifacts | Report-linked company context and optional AI wording |

The Supabase SQL migration adds owner-scoped career tables and grants the runtime only their required access. The existing PostgreSQL workflow scheduler and worker process all queued tasks. Hosted Supabase deployment and live provider calls are outside this local verification. M41 remains unstarted.

## Local operation

Start the existing API and worker with the same settings. Enable `FEATURE_CANDIDATE_INTELLIGENCE` and use the local operator API under `/v1/career` to save a consented profile. Candidate matching also requires `FEATURE_PROFILE_MATCHING`. Drafts require `FEATURE_CAREER_DRAFTS`. Résumé proposals require the existing private Storage and document processing settings.

Discovery requires `FEATURE_JOB_DISCOVERY` plus the existing M35 approved-board and external-access controls. Enable `FEATURE_IN_APP_MONITORING` and the profile notification preference for alerts. Set `CAREER_DISCOVERY_INTERVAL_MINUTES` above zero and enable the profile schedule preference for recurring discovery. Profiles and alert preferences default to no scheduled discovery and no in-app alerts.

```text
hiring-intelligence career queue discover_jobs <profile-id> <source-id>
hiring-intelligence career queue career_match <profile-id> <job-id>
hiring-intelligence career queue career_draft <profile-id> <job-id>
hiring-intelligence career queue resume_review <profile-id> <document-id>
hiring-intelligence career status <run-id>
hiring-intelligence career artifact <run-id>
```

The local API exposes profile read, write and deletion, discovery, résumé review, matching, draft generation, private artifact retrieval and alert read state. Progress is available through the existing workflow API. The draft endpoint accepts an optional `draft_type` query parameter.

## Prerequisites and evaluation

The existing M35 Greenhouse connector and its configured board allowlist are the discovery boundary. M31–M35 live provider acceptance, broader orchestration and additional connectors remain open. The career baseline reuses the fixture-validated portions of those modules and does not depend on live AI inference.

The matching evaluation uses one synthetic candidate–vacancy pair with two named requirements and one confirmed shared skill. The result was 50 percent skill overlap and one explicit gap. A synthetic résumé with one additional skill and an email produced two locatable skill proposals, and the confirmed profile remained unchanged. The resulting draft used the confirmed shared skill and left the recipient blank. This dataset does not establish accuracy across real vacancies, formats or candidate populations.

## Verified checks

| Command | Result |
| --- | --- |
| `python scripts/test_m04_database.py` | 242 passed on disposable PostgreSQL. All ten SQL migrations, seed and privilege checks passed. One Starlette test-client deprecation warning. |
| `python -m pytest tests/unit/test_m36_m40.py -q` | Three focused tests passed. |
| `ruff check .` and `ruff format --check .` | Passed. |
| `mypy apps sdk database engines providers tests scripts/test_m04_database.py` | Passed across 202 source files. |
| `docker compose config --quiet` and `uv lock --check --offline` | Passed. |
| `uv build --wheel` | Built the wheel. |
| `hiring-intelligence career --help` | Verified available CLI commands. |

The integration fixture also exercised scheduled and repeated manual discovery, deduplicated alerts, read state, private document skill extraction with simulated Storage, owner isolation and profile deletion cascading to private artifacts.
