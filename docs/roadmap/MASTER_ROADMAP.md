# Master roadmap

| Stage | Modules | Outcome |
| --- | --- | --- |
| 1 | M01–M06 | Engineering, contracts, Supabase persistence and workflow |
| 2 | M07–M11 | Structured vacancy and employer |
| 3 | M12–M17 | Permitted retrieval and traceable evidence |
| 4 | M18–M22 | Evidence-backed recruitment relationships |
| 5 | M23–M28 | Strict reports with official fallback |
| 6 | M29–M34 | Bounded, audited agent workflows |
| 7 | M35–M39 | Discovery, matching and opt-in opportunity alerts |
| 8 | M40–M43 | Personalized email and professional message drafts, editing/copy/export, manual application tracking and follow-up drafts |
| 9 | M44–M49 | API, auth, application UI and AI/research provider configuration |
| 10 | M50–M54 | Security, evaluations, performance and production readiness |

See the [tracker](MODULE_TRACKER.md) and [draft-only decision](../adr/007-draft-only.md).

Stage 1 places centralized configuration and secrets in M03. M04 consumes validated database and private storage settings.

M04 adds database persistence and private storage contracts. Hosted deployment remains a separate authorized operation.

M05 introduces durable workflow execution and a PostgreSQL task queue and asyncio worker. The first allowlisted workflow is synthetic diagnostics. Domain research orchestration belongs to M34.

M06 adds centralized redacted logging, correlation context, tracing, bounded metrics, audit persistence, readiness and optional local monitoring. It is local-first: no hosted telemetry is required. See the [observability architecture](../architecture/observability-architecture.md) and [Stage 1 review](../reports/STAGE_01_FOUNDATION_REVIEW.md).

Stage 1 passed local integration. Hosted rollout checks remain separate. See the [Foundation Review](../reports/STAGE_01_FOUNDATION_REVIEW.md).

M07–M10 now provide the job analysis baseline on the PostgreSQL worker. See the [integration review](../reports/M07_M10_INTEGRATION_REVIEW.md) for the separate acceptance states and open provider and company coverage.

The M11–M15 baseline uses the durable queue for role classification, approved company sources, private document processing and claim assessment. See the [acceptance and outstanding integration matrix](../reports/M11_M15_INTEGRATION_REVIEW.md).

The M16–M20 local baseline includes entity reviews, PostgreSQL lexical and vector retrieval, company profiles and evidence-gated route assessments. See the [milestone review](../reports/M16_M20_INTEGRATION_REVIEW.md) for coverage and outstanding gates.

The M21-M25 local baseline uses PostgreSQL graph snapshots, comparative route ranking and exact first-party organizational publication evidence. See the [module gate report](../reports/M21_M25_INTEGRATION_REVIEW.md).


M26–M30 add the local technical-verification, contact-report and synthetic-diagnostic baselines. Live contact validation, paid-provider accounting and live inference acceptance remain open. See the [milestone review](../reports/M26_M30_INTEGRATION_REVIEW.md).


M31–M35 add the supervised stored-job research flow and manual Greenhouse synchronization. The [integration review](../reports/M31_M35_INTEGRATION_REVIEW.md) records the local baseline and open gates.


M36–M40 add the local career-intelligence baseline with scheduled approved-source discovery, private candidate profiles and artifacts, exact skill matching, in-app alerts and deterministic drafts. See the [integration review](../reports/M36_M40_INTEGRATION_REVIEW.md) for acceptance gates.


M41–M45 add draft revision management, manual application records, grounded follow-up drafts and an authenticated career management baseline. See the [integration review](../reports/M41_M45_INTEGRATION_REVIEW.md) for open backend readiness gates.


M46–M50 add a functional frontend workspace, evidence and relationship views, read-only runtime settings and repository-scoped defensive verification. The [integration review](../reports/M46_M50_INTEGRATION_REVIEW.md) lists the remaining feature and release gates.


M51–M54 reconcile all 54 modules, add versioned evaluation and performance tooling, verify local recovery and container smoke, and record the [blocked production decision](../reports/FINAL_PRODUCTION_READINESS_REPORT.md).
