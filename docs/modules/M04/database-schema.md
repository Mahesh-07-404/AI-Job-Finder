# Database schema

The private hiring schema uses UUID keys, foreign keys with restrictive deletion, TIMESTAMPTZ for observations, NUMERIC for salary and cost projections, and versioned JSONB snapshots validated by the SDK. SQL migrations alone own DDL.

| Relations | Queryable fields and integrity |
| --- | --- |
| companies, company_domains | Normalized name, sites, domain and confirmation state. Company and hostname pairs are unique. |
| jobs, job_versions | Source and external ID pair, canonical URL, company, title, status, salary and observation dates. Changed job snapshots create versions. |
| research_sources, evidence_claims, evidence_records | Source policy and hash, claim subject and scoped job, observed time, evidence state, excerpt and locator. Observations are append-only for runtime. |
| recruitment_routes, hiring_relationships | Company, job, typed destination and supported evidence. Confirmed vacancy claims require evidence for that job. |
| verification_results | Independent provenance, ownership, relevance, freshness and deliverability, with route, provider and observation time. |
| research_runs | State, stage, idempotency key, duration boundaries and cost. Mutable state uses compare-and-set. |
| reports, report_evidence, report_recruitment_routes | Run, optional job and company, status, cost and links with immutable snapshots. |
| outreach_drafts, draft_revisions | Draft state, revision and optional job/report/route links. Draft revision numbers are unique per draft. |
| applications, application_events | Unique user and job pair; manual status and timestamped history. |
| document_assets | Unique bucket and object key, encoded owner in stable key and typed snapshot, positive size and SHA-256. |

Indexes cover referencing keys and common equality filters. The verification route/time index serves latest-first history; job observation time supports recency. Company relationships/departments and job source details live in domain snapshots. Candidate profile, provider accounting and audit tables are deferred to their owning modules. There is no vector table until the model and dimensions are chosen.

Runtime deletion is limited to document metadata and replacement company-domain projections. Data retention and purge require an authorized maintenance path that accounts for references and backup retention.
