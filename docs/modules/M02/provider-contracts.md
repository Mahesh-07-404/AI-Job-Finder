# Provider and repository contracts

| Provider port | Operation and typed output |
| --- | --- |
| JobSourceProvider | Extract a JobInput into an expected JobExtractionResult |
| SearchProvider | Search a bounded request and return SearchHit observations |
| ContentExtractionProvider | Extract a scoped ContentRequest into a SourceDocument |
| CompanyResolutionProvider | Resolve an input to possible or confirmed CompanyIdentity candidates |
| RecruitmentRouteProvider | Return evidence-linked RecruitmentFindings or another expected result |
| EvidenceRepository | Append immutable EvidenceRecord values and look up by record or claim UUID |
| EmailVerificationProvider | Evaluate technical deliverability for a published EmailVerificationRequest |
| LanguageModelProvider | Validate the concrete ModelResponse schema and preserve model ID and usage |
| EmbeddingProvider | Return a finite numeric vector, model ID and usage |
| WorkflowProvider | Start, inspect, cancel or retry ResearchRun snapshots |
| DocumentStorageProvider | Store, read and delete private documents by internal UUID |

Provider metadata identifies the adapter, capability set and port contract version. Calls are async and receive ExecutionContext except the evidence repository, whose caller owns transaction scope. Propagate asyncio task cancellation. Respect cancellation requested by the caller and let the use case own lifecycle transitions. Translate operational errors into safe SDK exceptions. Use typed results for expected outcomes where specified. A missing singular repository record returns None.

JobRepository looks up JobReference values. CompanyRepository supports domain lookup. RecruitmentRouteRepository lists company routes. EvidenceRepository and VerificationRepository preserve immutable observations. ResearchRunRepository supports optimistic compare-and-set. ReportRepository stores immutable reports by run. DraftRepository records versioned edits. ApplicationRepository records user-owned application states and manual changes. No port passes database sessions, vendor clients or connection URLs.
