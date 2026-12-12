# Repository map

| Folder | What belongs here |
| --- | --- |
| [apps/](../apps/) | FastAPI routes and composition, CLI, worker, and [Next.js frontend](../apps/web/) |
| [sdk/](../sdk/) | Domain models, provider contracts, and reusable policy logic |
| [engines/](../engines/) | Application services that coordinate SDKs, providers, and persistence |
| [providers/](../providers/) | Adapters for external research, job, and model services |
| [database/](../database/) | PostgreSQL repositories and transaction helpers |
| [supabase/](../supabase/) | Versioned SQL migrations, local configuration, seed data, and SQL checks |
| [tests/](../tests/) | Python tests. Browser and component tests live in [apps/web/](../apps/web/) |
| [evaluations/](../evaluations/) | Synthetic cases, evaluation runners, and benchmarks |
| [scripts/](../scripts/README.md) | Local database, container, and release validation commands |
| [infrastructure/](../infrastructure/) | Container definitions, monitoring, and deployment rehearsal |
| [.github/workflows/](../.github/workflows/) | CI and release rehearsal workflows |
| [agents/](../agents/) | Agent role documentation. Executable orchestration lives in the engines and SDK |

## Where to start

| Task | Entry point |
| --- | --- |
| Set up the API, worker, and web workspace | [Local setup](guides/LOCAL_SETUP.md) |
| Set environment variables | [Configuration template](../.env.example) |
| Understand the architecture or find a decision | [High-level design](architecture/HLD.md) and [ADRs](adr/) |
| Check module ownership and progress | [Module tracker](roadmap/MODULE_TRACKER.md) and [module documentation](modules/) |
| Reproduce evaluation results | [Evaluation index](../evaluations/README.md) |
| Rehearse deployment or recovery | [Deployment operations](../infrastructure/deployment/README.md) and [runbooks](runbooks/) |
| Check production readiness | [Final readiness report](reports/FINAL_PRODUCTION_READINESS_REPORT.md) |

Keep real settings in the ignored local `.env` file. The virtual environment, Node dependencies, caches, and build outputs are generated locally.
