# M02 acceptance criteria

| Gate | Evidence |
| --- | --- |
| Review M01 and the blueprint | Existing architecture docs, ADRs, tests, CI and M01 verification checked |
| Public imports and packaging | SDK imports, protocol exports and typed wheel verification |
| Shared models and foundational validation | Unit tests exercise jobs, evidence, companies, verification, budgets, reports, profiles, drafts and applications |
| Provider and repository ports | Static typing plus synthetic provider and repository tests |
| Independent verification | Technical validity, invalidity, accept-all and unknown cases cannot establish ownership |
| Versioned events and errors | Union, JSON Schema, redaction and invalid-version contract tests |
| Canonical reports and expected outcomes | recruitment_routes, empty outcomes, official fallback, limitations and typed failures |
| Draft-only and manual tracking | Delivery fields/states rejected and manual status changes require an actor |
| Regression and style | Existing M01 tests, Ruff and mypy pass |
| Documented scope and no cloud requirement | SDK guides, ADRs, report and accurate module tracker |

See the [implementation report](implementation-report.md) for recorded results and unverified environments.
