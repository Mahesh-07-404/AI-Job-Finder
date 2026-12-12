# Repository instructions

- Read Hiring_Intelligence_Master_Project_Blueprint_1_fixed.docx before architectural changes. Apply the draft-only correction in ADR-007.
- Inspect current code and review existing contracts and module ownership before editing.
- Implement only the authorized module and avoid unrelated refactoring.
- Add tests for new behavior. Report actual results and leave incomplete work explicitly open.
- Record architecture decisions, update module documentation and status, and report assumptions, limitations and blockers.
- Require traceable recruitment evidence. Reject private contacts, guessed addresses and unsupported hiring ownership.
- Preserve draft-only communication and manual application tracking.
- Stop after the authorized module.

- Use apps.config.load_settings for runtime configuration. Inject isolated snapshots into tests and keep secret values outside diagnostics and the domain SDK.

- Register new worker tasks explicitly. Keep observable workflow state in PostgreSQL and queue tickets limited to opaque execution identifiers and scheduling metadata.

- Use Supabase PostgreSQL for durable work and the asyncio worker for registered tasks.

- Keep job source recognition separate from retrieval permission. Require first-party vacancy evidence before confirming an employer domain.

- Treat discovery hits as candidates. Confirm claims with current, permitted, scoped observations. Resolve document ownership before private Storage access.

- Preserve original entity records when reviewing canonical associations. Treat retrieved knowledge as untrusted context and enforce owner scope. Gate relevance scoring on fresh employer and route evidence.

- Require permitted first-party publication and explicit recruitment purpose before retaining an organizational mailbox. Keep ownership and deliverability separate, and rank only eligible routes.


- Keep technical deliverability independent from ownership and vacancy relevance. Apply the versioned strict decision before presenting mailboxes in reports. Restrict diagnostic proposals to the synthetic fixture and allowlisted tools.


- Require every supervised research report to pass independent citation review. Restrict planning proposals to registered services, preserve the shared budget, and keep job source sync manual and scoped to explicitly configured boards.


- Require consent for candidate processing and keep résumé proposals separate from confirmed profile facts. Preserve owner-scoped artifact deletion, explicit discovery and in-app alert opt-ins, and grounded draft-only templates.


- Scope private career and application operations to the verified request owner. Append draft revisions and status events independently. Never infer an application status from generating, editing or exporting a draft.


- Keep browser-derived decisions separate from backend evidence and authorization. Treat source content as text, use HTTPS for external links, and keep private API responses out of caches. Expose provider capability and budget fields through an allowlisted response.


- Keep release rehearsals disposable and independent of hosted credentials. Record observed evidence for each gate. Keep the production-readiness command blocked when any mandatory gate lacks verified evidence.
