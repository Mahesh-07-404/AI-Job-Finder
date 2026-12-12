# Performance optimization report

The benchmark prebuilt jobs and one candidate, alternated the old and new paths for 41 trials, and checked exact equality of ordered job IDs on every trial. Times are local milliseconds.

| Jobs | Baseline p50 | Optimized p50 | Baseline p95 | Optimized p95 |
| --- | ---: | ---: | ---: | ---: |
| 20 | 0.7142 | 0.0770 | 0.8019 | 0.1043 |
| 100 | 3.0455 | 0.3937 | 3.9519 | 0.4905 |
| 5,000 | 95.9644 | 16.8600 | 153.9999 | 28.9702 |

The worker uses the optimized function through normal discovery. The current source connector retains at most 100 listings per run. The 5,000-job case tests scaling behavior of the SDK and is outside that operational cap. Timings exclude HTTP, persistence and network travel.
