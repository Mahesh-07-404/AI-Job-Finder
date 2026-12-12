# Full project capability and gap analysis

The table reconciles the module tracker with the milestone reviews and current local regression evidence. Historical hosted checks retain their original scope. The release rehearsal did not rerun them.

| Module | Capability | Current acceptance | Evidence and open gates |
| --- | --- | --- | --- |
| M01 | Architecture & monorepo | Complete | [Review](STAGE_01_FOUNDATION_REVIEW.md) |
| M02 | Core SDK & contracts | Complete | [Review](STAGE_01_FOUNDATION_REVIEW.md) |
| M03 | Configuration & secrets | Complete | [Review](STAGE_01_FOUNDATION_REVIEW.md) |
| M04 | Database & storage SDK | Complete locally (hosted pending) | [Review](STAGE_01_FOUNDATION_REVIEW.md) |
| M05 | Workflow & task SDK | Complete locally (hosted smoke passed) | [Review](STAGE_01_FOUNDATION_REVIEW.md) |
| M06 | Logging & observability | Complete locally (hosted smoke passed) | [Review](STAGE_01_FOUNDATION_REVIEW.md) |
| M07 | Universal URL resolver | Implemented, local checks passed | [Review](M07_M10_INTEGRATION_REVIEW.md) |
| M08 | Job posting extraction | Implemented, fixture checks passed; live verification open | [Review](M07_M10_INTEGRATION_REVIEW.md) |
| M09 | Job normalization | Implemented, local checks passed for supported rules | [Review](M07_M10_INTEGRATION_REVIEW.md) |
| M10 | Company identity resolution | First-party path verified locally; broader coverage open | [Review](M07_M10_INTEGRATION_REVIEW.md) |
| M11 | Department & role classification | Local classification gate passed | [Review](M11_M15_INTEGRATION_REVIEW.md) |
| M12 | Search provider SDK | Adapters fixture-tested; live verification open | [Review](M11_M15_INTEGRATION_REVIEW.md) |
| M13 | Permitted content extraction | Local extraction gates passed; live verification open | [Review](M11_M15_INTEGRATION_REVIEW.md) |
| M14 | Document processing | Local parser and mocked Storage passed; live verification open | [Review](M11_M15_INTEGRATION_REVIEW.md) |
| M15 | Evidence engine | Local assessment gate passed for scoped evidence | [Review](M11_M15_INTEGRATION_REVIEW.md) |
| M16 | Entity resolution | Core matching and review gates passed locally; broader entities open | [Review](M16_M20_INTEGRATION_REVIEW.md) |
| M17 | RAG / knowledge retrieval | Disposable pgvector gate passed; live semantic validation open | [Review](M16_M20_INTEGRATION_REVIEW.md) |
| M18 | Company intelligence | Scoped profile verified locally; broader sources open | [Review](M16_M20_INTEGRATION_REVIEW.md) |
| M19 | Recruitment responsibility | Published URL policy verified locally; live coverage open | [Review](M16_M20_INTEGRATION_REVIEW.md) |
| M20 | Hiring relevance analysis | Independent scoring verified locally; broader evaluation open | [Review](M16_M20_INTEGRATION_REVIEW.md) |
| M21 | Hiring relationship graph | Local graph and evidence gates passed | [Review](M21_M25_INTEGRATION_REVIEW.md) |
| M22 | Contact relevance ranking | Local ranking and fallback gates passed | [Review](M21_M25_INTEGRATION_REVIEW.md) |
| M23 | Contact provider SDK | Official-source adapter fixture-tested; live access open | [Review](M21_M25_INTEGRATION_REVIEW.md) |
| M24 | Published email discovery | Organizational publication fixtures passed; broader sources open | [Review](M21_M25_INTEGRATION_REVIEW.md) |
| M25 | Ownership evidence | Local scoped ownership gates passed; live freshness open | [Review](M21_M25_INTEGRATION_REVIEW.md) |
| M26 | Email validation SDK | Baseline verified in fixtures. Live provider open. | [Review](M26_M30_INTEGRATION_REVIEW.md) |
| M27 | Strict verification policy | Policy baseline. External calibration open. | [Review](M26_M30_INTEGRATION_REVIEW.md) |
| M28 | Contact report | Report baseline. MVP acceptance open. | [Review](M26_M30_INTEGRATION_REVIEW.md) |
| M29 | AI model gateway | Synthetic gateway baseline. Live inference and paid-provider accounting open. | [Review](M26_M30_INTEGRATION_REVIEW.md) |
| M30 | Agent runtime & tools | Synthetic diagnostic baseline with checkpoint recovery. Live model exercise open. | [Review](M26_M30_INTEGRATION_REVIEW.md) |
| M31 | Research planning | Stored-job planning baseline. Live model acceptance open. | [Review](M31_M35_INTEGRATION_REVIEW.md) |
| M32 | Hiring intelligence agent | Route collection baseline. Broader delegation open. | [Review](M31_M35_INTEGRATION_REVIEW.md) |
| M33 | Verification agent | Independent route review baseline. Wider claim coverage open. | [Review](M31_M35_INTEGRATION_REVIEW.md) |
| M34 | Supervisor orchestration | Durable supervisor baseline. Reassessment and parallel execution open. | [Review](M31_M35_INTEGRATION_REVIEW.md) |
| M35 | Job source connectors | Manual Greenhouse sync fixture-tested. Live and additional sources open. | [Review](M31_M35_INTEGRATION_REVIEW.md) |
| M36 | Automated job discovery | Scheduled discovery baseline. Live sources open. | [Review](M36_M40_INTEGRATION_REVIEW.md) |
| M37 | Candidate profile intelligence | Private profile and résumé skill proposal baseline. Broader extraction open. | [Review](M36_M40_INTEGRATION_REVIEW.md) |
| M38 | Job matching | Explicit skill matching and ranking baseline. Semantic evaluation open. | [Review](M36_M40_INTEGRATION_REVIEW.md) |
| M39 | Monitoring & notifications | In-app discovery alerts baseline. Other events open. | [Review](M36_M40_INTEGRATION_REVIEW.md) |
| M40 | Personalized email and professional message generation | Private deterministic drafts baseline. Report-linked context and AI open. | [Review](M36_M40_INTEGRATION_REVIEW.md) |
| M41 | Draft editing, copying and export | Draft revisions and exports baseline. Browser copy workflow open. | [Review](M41_M45_INTEGRATION_REVIEW.md) |
| M42 | Manual application tracking | Manual tracking and history baseline. Reminder delivery open. | [Review](M41_M45_INTEGRATION_REVIEW.md) |
| M43 | Follow-up draft generation | Grounded follow-up baseline. Additional templates open. | [Review](M41_M45_INTEGRATION_REVIEW.md) |
| M44 | REST API & client SDK | Versioned API and typed client baseline. Exhaustive coverage open. | [Review](M41_M45_INTEGRATION_REVIEW.md) |
| M45 | Authentication & authorization | Supabase Auth and scoped career API baseline. Live validation open. | [Review](M41_M45_INTEGRATION_REVIEW.md) |
| M46 | Frontend design system | Responsive workspace baseline. Full catalog and recovery flows open. | [Review](M46_M50_INTEGRATION_REVIEW.md) |
| M47 | Research dashboard | Connected workspace baseline. Authenticated research exposure open. | [Review](M46_M50_INTEGRATION_REVIEW.md) |
| M48 | Contact & evidence UI | Report, evidence and relationship views baseline. Broader validation open. | [Review](M46_M50_INTEGRATION_REVIEW.md) |
| M49 | AI and research provider configuration | Read-only capabilities and budgets. Editable settings and usage open. | [Review](M46_M50_INTEGRATION_REVIEW.md) |
| M50 | Security & privacy validation | Local defensive review baseline. Production release gate open. | [Review](M46_M50_INTEGRATION_REVIEW.md) |
| M51 | AI evaluation & benchmark | Synthetic evaluation baseline verified. Live model and retrieval metrics open. | [Review](M51_M54_INTEGRATION_REVIEW.md) |
| M52 | Performance optimization | Measured discovery-ranking optimization verified. Full-stack performance open. | [Review](M51_M54_INTEGRATION_REVIEW.md) |
| M53 | CI/CD & deployment | Local container and database restore rehearsal verified. Hosted staging open. | [Review](M51_M54_INTEGRATION_REVIEW.md) |
| M54 | Production readiness | Final reconciliation recorded. Production release blocked. | [Review](M51_M54_INTEGRATION_REVIEW.md) |

The main production blockers are authenticated research coverage, live Auth and Storage acceptance, provider quality and cost evidence, production-shaped performance, approved staging and hosted recovery.
