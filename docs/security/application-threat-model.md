# Application threat model

| Boundary | Protected asset | Control in the baseline |
| --- | --- | --- |
| Browser and API | Bearer token | Approved API origin, TLS outside loopback, no redirects |
| User and private data | Profiles, files, drafts, records | API owner checks, runtime RLS, private retrieval |
| Research and external data | Provenance and recruiter claims | Approved sources, evidence gates and independent review |
| Model and tool runtime | Scoped actions | Registered tools, budgets and read-only diagnostic |
| Deployment and settings | Keys and configuration | Backend-only secrets, allowlisted capability response |
