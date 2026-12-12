# M31–M35 integration review

| Module | Implemented baseline | Open acceptance |
| --- | --- | --- |
| M31 | Stored-job planning, bounded local-model priority proposal and deterministic fallback | Live Ollama acceptance and richer plan revision |
| M32 | M28-backed route findings with citations | Broader research and classification delegation |
| M33 | Independent exact-claim, scope and freshness review | Broader claim classes and correction proposals |
| M34 | Durable sequential supervisor and M28 report publication | Parallel delegation and reassessment |
| M35 | Approved Greenhouse board sync with normalization and deduplication | Live board validation, additional connectors, paging and delta sync |

No new SQL migration is required. The existing PostgreSQL task-result payload stores plans, findings and reviews. The listing write uses the existing job and evidence persistence. Hosted infrastructure and provider calls were excluded from local fixture verification.

## Local operation

Enable `FEATURE_AGENT_RESEARCH` with `FEATURE_CONTACT_REPORTING`, `FEATURE_CONTACT_OWNERSHIP` and `FEATURE_RECRUITMENT_RANKING`. Enable `FEATURE_JOB_SOURCE_SYNC` and `SECURITY_ALLOW_EXTERNAL_PROVIDERS` to manually sync one of the board slugs in `JOB_APPROVED_GREENHOUSE_BOARDS`. Run the API and worker with the same settings. To opt in to the model proposal, configure loopback Ollama using the M29 settings. The model receives only fixed information-gap categories. The deterministic validator controls service order and rejects an unsupported priority. The worker entry point is `python -m apps.worker`.

```text
hiring-intelligence agent-research run <job-id>
hiring-intelligence agent-research result <run-id>
hiring-intelligence job-sources list
hiring-intelligence job-sources sync <source-id>
hiring-intelligence job-sources result <run-id>
```

The API exposes `POST /v1/jobs/{job_id}/agent-research`, progress, plan, result and cancellation routes under `/v1/agent-research/{run_id}`, `GET /v1/job-sources`, `POST /v1/job-sources/{source_id}/sync` and source sync progress and result under `/v1/job-sources/runs/{run_id}`. M28 export and evidence endpoints accept the final supervised report ID.

## Verified results

| Command | Result |
| --- | --- |
| `python scripts/test_m04_database.py` | 239 passed on disposable PostgreSQL. All nine migrations, seed and privilege checks passed. One Starlette test-client deprecation warning. |
| `python -m pytest tests/unit/test_m31_m35.py tests/unit/test_m27_m30.py -q` | 12 passed. |
| `ruff check .` and `ruff format --check .` | Passed. |
| `mypy apps sdk database engines providers tests scripts/test_m04_database.py` | Passed across 196 source files. |
| `docker compose config --quiet` and `uv lock --check --offline` | Passed. |
| `uv build --wheel` | Built the wheel. |
| `hiring-intelligence agent-research --help` and `hiring-intelligence job-sources --help` | Both CLI command groups registered. |

The fixture benchmark checked that supervised and deterministic reports retained the same two routes, citations and official fallback. Independent review rejected the conflicting-evidence fixture. The same integration test used a replacement worker for each step, cancelled a queued research run and synchronized the same synthetic Greenhouse listing twice. Hosted Supabase and live provider acceptance were outside these checks. M36 remains unstarted.
