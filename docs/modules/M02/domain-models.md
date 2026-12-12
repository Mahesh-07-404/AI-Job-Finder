# Domain models

| Area | Contracts and invariants |
| --- | --- |
| Jobs | JobInput accepts URL, pasted text, or company and title. JobPosting, JobLocation, JobRequirements, JobReference, JobSource, JobExtractionResult and SalaryRange distinguish internal UUIDs, namespaced source IDs and nullable observations. Experience uses months. |
| Companies | CompanyIdentity, CompanyDomain, CompanyRelationship, Department and CompanyResolutionResult preserve possible matches, official domain evidence, parent/subsidiary links and agencies. Confirmation requires supporting references. |
| Recruitment | RecruitmentRoute, HiringRelationship, RecruitmentResponsibility and RecruitmentResearchResult represent explicitly published routes. Vacancy-specific confirmation needs references for the same job. |
| Evidence | EvidenceSource, EvidenceClaim, EvidenceRecord, EvidenceReference, EvidenceAssessment and SourcePolicy preserve source permission, claim, citation, observation dates and contradictions. |
| Verification | VerificationRequest, EmailVerificationRequest, OwnershipAssessment, HiringRelevanceAssessment, FreshnessAssessment, DeliverabilityAssessment and VerificationResult track independent facts. Only a published email route can enter a technical email check. |
| Research | ResearchRequest, ResearchRun, ResearchStage, ResearchBudget, ResearchUsage, ResearchProgress and ResearchResult describe snapshots and outcomes. Cost uses Decimal and an explicit currency. Unknown usage stays null. |
| Reports | HiringIntelligenceReport, ReportSummary, ReportLimitation and ReportStatus distinguish completion, partial results, not-found with official fallback, and failure with an error. Report emails require publication plus supported provenance and ownership. |
| Profiles | CandidateProfile, CandidateSkill, CandidateExperience, CandidateEducation and JobPreferences hold limited user-provided employment information. |
| Drafts | OutreachDraft, DraftRequest, DraftRevision, DraftExport, DraftType and DraftStatus cover drafting, editing and export. Any populated recipient must match the published route. |
| Manual applications | ApplicationRecord and ApplicationStatusChange model explicit user-entered changes. Local draft export leaves the application status independent. |

Timestamps normalize to UTC. Required identifiers, nonblank data, HTTP(S) URL structure and relevant cross-field consistency are validated offline. The models cannot establish whether a source is actually authoritative or whether its content supports an asserted fact. Later modules dereference evidence, verify claims and own storage and transition enforcement.
