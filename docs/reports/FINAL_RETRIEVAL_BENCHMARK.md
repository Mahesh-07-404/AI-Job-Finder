# Local retrieval benchmark

Run `uv run --locked python scripts/test_m04_database.py --retrieval-benchmark`. The harness creates a disposable PostgreSQL instance and uses the production repository methods under the runtime role. The fixture indexes 256 synthetic chunks across two owners. Each owner has an equally relevant match, so a foreign result fails the benchmark. Timings include transaction overhead and exclude one warm-up query per mode.

| Mode | Timed queries | Recall@5 | Foreign results | Median | p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lexical | 40 | 100% | 0 | 6.73 ms | 9.30 ms |
| Vector | 40 | 100% | 0 | 8.89 ms | 23.97 ms |

The full database suite passed 249 tests in the same run. The fixture uses predefined vectors and one query, so production-shaped retrieval quality, embedding providers and load remain unverified.
