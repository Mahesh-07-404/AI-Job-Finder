# M26–M30 integration review

| Module | Acceptance | Open work |
| --- | --- | --- |
| M26 | Technical validation baseline | Live DNS and authorized mailbox-provider acceptance |
| M27 | Deterministic strict policy baseline | External calibration with permitted evidence |
| M28 | Durable contact report baseline | Real-world MVP acceptance |
| M29 | Synthetic structured gateway baseline | General provider contracts and routing, paid-provider accounting and live inference |
| M30 | Bounded diagnostic baseline | General tool contracts and live model exercise |

Implementation lives in `sdk/contacts`, `sdk/research`, `providers/research`, `engines/research/contact_intelligence.py` and the versioned operator API/CLI. The existing PostgreSQL worker executes the new objectives. Draft-only communication and manual application tracking remain in force.

The acceptance suite uses isolated settings, synthetic records, mocked provider transport and disposable PostgreSQL. Hosted Supabase changes, production provider calls and external communication are outside this milestone validation.

## Operator commands

Use `apps.config.load_settings` with the local database and worker setup from the README. Enable `WORKER_ENABLED` and the required feature flags from `.env.example` in both the API and worker environment. Start a worker with `python -m apps.worker`. The CLI uses the same database configuration as the worker.

```text
hiring-intelligence contact-intelligence validate <stored-route-id>
hiring-intelligence contact-intelligence report <stored-job-id>
hiring-intelligence contact-intelligence diagnostic
hiring-intelligence contact-intelligence result <run-id>
```

For local Ollama set `AI_ENABLED=true`, `AI_PROVIDER=ollama`, `AI_MODEL` to an installed model and `OLLAMA_BASE_URL` to a loopback IP from the worker process. The existing external-access configuration gate also applies to enabled AI. Run the worker directly on the host when the Ollama process listens on host loopback. The deterministic diagnostic requires no provider configuration.

## API inventory

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/v1/recruitment/routes/{route_id}/validate` | Queue technical validation |
| GET | `/v1/recruitment/routes/{route_id}/verification` | Read verification history |
| POST | `/v1/jobs/{job_id}/contact-intelligence` | Queue deterministic report |
| GET | `/v1/contact-intelligence/{run_id}` | Read report progress |
| GET | `/v1/reports/{report_id}` | Read the owned report |
| GET | `/v1/reports/{report_id}/evidence` | Resolve its citations |
| GET | `/v1/reports/{report_id}/export` | Export JSON or Markdown |
| GET | `/v1/providers/verification/capabilities` | Read validation feature availability |
| GET | `/v1/providers/ai/capabilities` | Read diagnostic provider availability |
| POST | `/v1/agents/diagnostic` | Queue the synthetic diagnostic |
| GET | `/v1/agents/runs/{run_id}` | Read its final result |
| GET | `/v1/agents/runs/{run_id}/progress` | Read step progress |
| POST | `/v1/agents/runs/{run_id}/cancel` | Cancel owned run |

## Persistence and evaluation

The code stores backward-compatible JSON fields in the existing verification observations and workflow task results. It adds no schema migrations. The recruitment fixture uses a synthetic vacancy, confirmed first-party identity, a published role mailbox, invalid publication alternatives, mocked DNS and a simulated mailbox provider. The diagnostic fixture commits the read checkpoint, then uses a replacement worker to finish. The model fixture sends both a schema-valid proposal and an unregistered tool proposal through a mocked transport.

The live contact MVP gate remains open. M31 was outside the requested scope and its readiness depends on the remaining provider and MVP acceptance gates.

## Validation results

| Command | Result |
| --- | --- |
| `python scripts/test_m04_database.py` | 235 passed. Applied nine migrations, seed and privilege checks on disposable PostgreSQL. One Starlette test-client deprecation warning. |
| `python -m pytest tests/unit/test_m26_validation.py tests/unit/test_m27_m30.py -q` | 15 passed. |
| `ruff check .` | Passed. |
| `mypy apps sdk database engines providers tests scripts/test_m04_database.py` | Passed across 188 source files. |
| `docker compose config --quiet` | Passed. |
| `python -m uv lock --check --offline` | Passed. |
| `python -m uv build --wheel` | Built the wheel with the workspace version. |
| `hiring-intelligence contact-intelligence --help` | Registered result, validate, report and diagnostic commands. |
