# Release validation scripts

| Command | Scope |
| --- | --- |
| `python scripts/test_m04_database.py` | Disposable PostgreSQL migrations and integration suite |
| `python scripts/test_m04_database.py --restore` | Adds logical restore, row-count checks and privilege validation inside the disposable engine |
| `python scripts/test_m04_database.py --retrieval-benchmark` | Adds synthetic lexical and vector relevance, isolation and latency checks on the same disposable engine |
| `python scripts/smoke_release.py` | Local Docker API and web image builds and HTTP smoke checks |
| `python scripts/check_release_gates.py` | Validates the checked-in gate record |
| `python scripts/check_release_gates.py --require-ready` | Returns exit 2 while any required gate remains open |
| `python -m evaluations.run_release_evaluation` | Versioned synthetic gold cases |
| `python -m evaluations.benchmark_ranking` | Local identical-output ranking comparison |

Use `uv run --locked` with the commands above. None of these tools deploys externally.
