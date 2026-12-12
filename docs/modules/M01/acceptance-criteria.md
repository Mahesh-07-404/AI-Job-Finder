# M01 acceptance criteria

| Requirement | Evidence |
| --- | --- |
| Maintainable monorepo and boundaries | Repository layout, dependency ownership and reserved module directories |
| Dependencies install | Locked uv and pnpm installs |
| FastAPI starts and both endpoints work | Host HTTP smoke and automated endpoint/lifespan tests |
| CLI commands work | Installed help, version and doctor smoke checks |
| Configuration validation and secret handling | Environment, dotenv, failure and output redaction tests |
| Valid frontend workspace | Lint, type checking, production build and page smoke |
| Valid development Compose | API, optional worker profile, service probes and loopback API smoke |
| Supabase foundation | Local CLI configuration, single SQL migration directory, TLS validation and offline tests |
| Automated tests pass | Pytest |
| Lint and formatting pass | Ruff and ESLint |
| Static type checking passes | Mypy and TypeScript |
| Architecture and ADRs exist | HLD, repository and dependency design, ADR-001 through ADR-010 |
| Security baseline exists | Threat model, contact policy, baseline, secret scanner and dependency review instructions |
| Complete tracker | 54 rows across ten stages with dependencies and gates |
| Draft-only policy | HLD, ADR-007, security policy, contributor instructions and tracker updates |
| No real credentials | Example and test values only, ignored dotenv and Gitleaks scan |
| Future statuses truthful | M02–M54 remain open |

See [implementation results](implementation-report.md) for the verified outcomes.
