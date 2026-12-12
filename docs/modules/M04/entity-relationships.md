# Entity relationships

```mermaid
erDiagram
  companies ||--o{ company_domains : lists
  companies o|--o{ jobs : identifies
  jobs ||--o{ job_versions : versions
  jobs o|--o{ evidence_claims : scopes
  evidence_claims ||--o{ evidence_records : supports
  research_sources ||--o{ evidence_records : supplies
  evidence_records ||--o{ recruitment_routes : supports
  companies ||--o{ recruitment_routes : owns
  jobs o|--o{ recruitment_routes : scopes
  recruitment_routes ||--o{ verification_results : observes
  research_runs ||--o{ reports : produces
  reports ||--o{ report_evidence : links
  evidence_records ||--o{ report_evidence : referenced
  reports ||--o{ report_recruitment_routes : links
  recruitment_routes ||--o{ report_recruitment_routes : referenced
  reports ||--o{ hiring_relationships : snapshots
  recruitment_routes ||--o{ hiring_relationships : classifies
  reports o|--o{ outreach_drafts : informs
  outreach_drafts ||--o{ draft_revisions : versions
  jobs ||--o{ applications : tracks
  applications ||--o{ application_events : records
```

Document metadata is separate from the object service and uses a stable UUID and bucket key.
