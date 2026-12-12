# Module tracker

Dependencies use module numbers. Gates come from the blueprint with the draft-only revisions in ADR-007.

## Stage 1 — Core foundation

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M01 | Architecture & monorepo | — | Workspace boots, Supabase configuration foundation, architecture decisions and CI skeleton documented. | Complete |
| M02 | Core SDK & contracts | 01 | Typed models, interfaces and errors pass unit and contract tests. | Complete |
| M03 | Configuration & secrets | 01–02 | Fail safely on missing config and redact secrets in diagnostics. | Complete |
| M04 | Database & storage SDK | 02–03 | Private schema, repositories, runtime privileges and rollback verified on disposable PostgreSQL. | Complete locally (hosted pending) |
| M05 | Workflow & task SDK | 02–04 | PostgreSQL queue and asyncio worker provide durable execution, retries, cancellation and lease recovery. | Complete locally (hosted smoke passed) |
| M06 | Logging & observability | 02–05 | Redaction, separate worker metrics and API-to-worker traces verified locally. | Complete locally (hosted smoke passed) |

## Stage 2 — Job intelligence

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M07 | Universal URL resolver | 01–03 | Recognizes supported source and safely rejects restricted URLs. | Implemented, local checks passed |
| M08 | Job posting extraction | 07 | Permitted fixtures and pasted descriptions parse correctly. | Implemented, fixture checks passed; live verification open |
| M09 | Job normalization | 02,08 | Canonical job fields; unknown values remain null. | Implemented, local checks passed for supported rules |
| M10 | Company identity resolution | 09 | Employer/domain ambiguity handled with evidence. | First-party path verified locally; broader coverage open |
| M11 | Department & role classification | 09–10 | Classification gives reason, evidence and unknown state. | Local classification gate passed |

## Stage 3 — Deep research

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M12 | Search provider SDK | 02–03 | Mock adapter, budgets and source permissions tested. | Adapters fixture-tested; live verification open |
| M13 | Permitted content extraction | 07,12 | Safe retrieval, timeouts and restriction handling. | Local extraction gates passed; live verification open |
| M14 | Document processing | 13 | Text/PDF inputs parsed in controlled environment. | Local parser and mocked Storage passed; live verification open |
| M15 | Evidence engine | 04,13–14 | Claims have source, timestamp and reference. | Local assessment gate passed for scoped evidence |
| M16 | Entity resolution | 10,15 | Conflicting companies and identities stay unresolved. | Core matching and review gates passed locally; broader entities open |
| M17 | RAG / knowledge retrieval | 15–16 | Evidence retrieval grounded; no unsupported claims. | Disposable pgvector gate passed; live semantic validation open |

## Stage 4 — Hiring intelligence

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M18 | Company intelligence | 10,15–16 | Official organization and recruitment context resolved. | Scoped profile verified locally; broader sources open |
| M19 | Recruitment responsibility | 18 | Identifies public recruitment designations; no unrelated contacts. | Published URL policy verified locally; live coverage open |
| M20 | Hiring relevance analysis | 11,19 | Confirmed and general roles distinguished. | Independent scoring verified locally; broader evaluation open |
| M21 | Hiring relationship graph | 15,20 | Each vacancy-to-route edge has evidence. | Local graph and evidence gates passed |
| M22 | Contact relevance ranking | 21 | Explicit vacancy evidence outranks general routes. | Local ranking and fallback gates passed |

## Stage 5 — Contact intelligence

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M23 | Contact provider SDK | 12,15 | Adapter only accepts permitted recruitment data. | Official-source adapter fixture-tested; live access open |
| M24 | Published email discovery | 19,23 | Returns designated recruitment addresses; no guesses. | Organizational publication fixtures passed; broader sources open |
| M25 | Ownership evidence | 15,24 | Address association supported or marked unknown. | Local scoped ownership gates passed; live freshness open |
| M26 | Email validation SDK | 23–25 | Provider statuses mapped without overclaiming. | Baseline verified in fixtures. Live provider open. |
| M27 | Strict verification policy | 20–26 | Unsupported, inferred or inappropriate contacts excluded. | Policy baseline. External calibration open. |
| M28 | Contact report | 21–27 | Report includes sources, states, caveats and official fallback. | Report baseline. MVP acceptance open. |

## Stage 6 — Agentic AI

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M29 | AI model gateway | 02–03 | Typed outputs, budget controls and mocked provider tests. | Synthetic gateway baseline. Live inference and paid-provider accounting open. |
| M30 | Agent runtime & tools | 05,29 | Allowlisted tools, bounded execution and audit. | Synthetic diagnostic baseline with checkpoint recovery. Live model exercise open. |
| M31 | Research planning | 12–17,30 | Produces scoped, budgeted research plan. | Stored-job planning baseline. Live model acceptance open. |
| M32 | Hiring intelligence agent | 18–22,30 | Evidence-linked classification, no invented roles. | Route collection baseline. Broader delegation open. |
| M33 | Verification agent | 25–27,30 | Flags contradictions; cannot bypass policy. | Independent route review baseline. Wider claim coverage open. |
| M34 | Supervisor orchestration | 28,31–33 | One job request yields complete or truthful partial report. | Durable supervisor baseline. Reassessment and parallel execution open. |

## Stage 7 — Opportunity intelligence

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M35 | Job source connectors | 07–09,12 | Permitted connectors pass contract tests. | Manual Greenhouse sync fixture-tested. Live and additional sources open. |
| M36 | Automated job discovery | 05,35 | Scheduled discovery, deduplication and freshness. | Scheduled discovery baseline. Live sources open. |
| M37 | Candidate profile intelligence | 02,04 | Consent-based skill/profile extraction. | Private profile and résumé skill proposal baseline. Broader extraction open. |
| M38 | Job matching | 09,36–37 | Explainable relevance; no hiring probability claims. | Explicit skill matching and ranking baseline. Semantic evaluation open. |
| M39 | Monitoring & notifications | 36,38 | Opt-in alerts, no duplicate notifications. | In-app discovery alerts baseline. Other events open. |

## Stage 8 — Application intelligence

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M40 | Personalized email and professional message generation | 28,29 | Factual drafts and subject lines are grounded in the report. | Private deterministic drafts baseline. Report-linked context and AI open. |
| M41 | Draft editing, copying and export | 40 | Users can edit, copy and export draft content locally. | Draft revisions and exports baseline. Browser copy workflow open. |
| M42 | Manual application tracking | 04,28 | User-entered statuses and history persist. | Manual tracking and history baseline. Reminder delivery open. |
| M43 | Follow-up draft generation | 41–42 | Users can generate an editable follow-up grounded in application history. | Grounded follow-up baseline. Additional templates open. |

## Stage 9 — User application

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M44 | REST API & client SDK | 34 | Versioned endpoints, typed client and tests. | Versioned API and typed client baseline. Exhaustive coverage open. |
| M45 | Authentication & authorization | 03,44 | Access tests; required before external exposure. | Supabase Auth and scoped career API baseline. Live validation open. |
| M46 | Frontend design system | 01 | Accessible components and consistent layout. | Responsive workspace baseline. Full catalog and recovery flows open. |
| M47 | Research dashboard | 44–46 | URL input, run status, error and history views. | Connected workspace baseline. Authenticated research exposure open. |
| M48 | Contact & evidence UI | 28,47 | Separate statuses, cited routes and clear fallback. | Report, evidence and relationship views baseline. Broader validation open. |
| M49 | AI and research provider configuration | 45–48 | AI and research provider settings, consent, revocation and deletion are validated. | Read-only capabilities and budgets. Editable settings and usage open. |

## Stage 10 — Production engineering

| Module | Responsibility | Depends on | Acceptance gate | Status |
| --- | --- | --- | --- | --- |
| M50 | Security & privacy validation | All relevant | Threat model, policy and data deletion tests pass. | Local defensive review baseline. Production release gate open. |
| M51 | AI evaluation & benchmark | 28,34 | Gold dataset; report coverage and error metrics. | Synthetic evaluation baseline verified. Live model and retrieval metrics open. |
| M52 | Performance optimization | 51 | Measured latency, cost and retry improvements. | Measured discovery-ranking optimization verified. Full-stack performance open. |
| M53 | CI/CD & deployment | 44–52 | Reproducible build, backup/restore and rollback. | Local API, web, worker and database restore rehearsals verified. Hosted staging and recovery open. |
| M54 | Production readiness | 50–53 | End-to-end acceptance and documented limitations. | Final reconciliation recorded. Production release blocked. |
