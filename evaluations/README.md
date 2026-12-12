# Evaluations

Run commands from the repository root using the locked Python environment.

| Goal | Command |
| --- | --- |
| Check versioned synthetic release outcomes | `uv run --locked python -m evaluations.run_release_evaluation` |
| Compare discovery ranking implementations | `uv run --locked python -m evaluations.benchmark_ranking` |
| Measure owner-scoped retrieval | `uv run --locked python scripts/test_m04_database.py --retrieval-benchmark` |

[Fixtures](fixtures/) · [Dataset notes](datasets/README.md) · [Benchmark notes](benchmarks/README.md) · [Results index](reports/README.md)
