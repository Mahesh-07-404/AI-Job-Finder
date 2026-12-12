-- Synthetic local-only fixtures. Never apply to a hosted project.
begin;
insert into hiring.companies (id, payload, normalized_name, official_name)
values ('00000000-0000-4000-8000-000000000001', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000001","official_name":"Example Technologies","status":"possible"}'::jsonb, 'example technologies', 'Example Technologies')
on conflict (id) do nothing;

insert into hiring.jobs (id, payload, company_id, source, external_id, status, title, first_observed_at)
values ('00000000-0000-4000-8000-000000000002', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000002","title":"SOC Analyst","source":"ats","company_id":"00000000-0000-4000-8000-000000000001","external_id":"synthetic-local","first_observed_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000001', 'ats', 'synthetic-local', 'unknown', 'SOC Analyst', '2026-12-10T08:00:00Z')
on conflict (id) do nothing;

insert into hiring.job_versions (id, payload, job_id, observed_at)
values ('00000000-0000-4000-8000-000000000003', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000002","title":"SOC Analyst","source":"ats","company_id":"00000000-0000-4000-8000-000000000001","external_id":"synthetic-local","first_observed_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000002', '2026-12-10T08:00:00Z')
on conflict (id) do nothing;

insert into hiring.research_sources (id, payload, url, permission, retrieved_at)
values ('00000000-0000-4000-8000-000000000004', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000004","url":"https://example.com/careers","source_type":"official_site","retrieved_at":"2026-12-10T08:00:00Z","policy":{"permission":"permitted"}}'::jsonb, 'https://example.com/careers', 'permitted', '2026-12-10T08:00:00Z')
on conflict (id) do nothing;

insert into hiring.evidence_claims (id, payload, subject_id, job_id, category)
values ('00000000-0000-4000-8000-000000000005', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000005","subject_id":"00000000-0000-4000-8000-000000000007","job_id":"00000000-0000-4000-8000-000000000002","category":"recruitment_route","statement":"Example official application form."}'::jsonb, '00000000-0000-4000-8000-000000000007', '00000000-0000-4000-8000-000000000002', 'recruitment_route')
on conflict (id) do nothing;

insert into hiring.evidence_records (id, payload, claim_id, source_id, status, observed_at, locator)
values ('00000000-0000-4000-8000-000000000006', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000006","source":{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000004","url":"https://example.com/careers","source_type":"official_site","retrieved_at":"2026-12-10T08:00:00Z","policy":{"permission":"permitted"}},"claim":{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000005","subject_id":"00000000-0000-4000-8000-000000000007","job_id":"00000000-0000-4000-8000-000000000002","category":"recruitment_route","statement":"Example official application form."},"observed_at":"2026-12-10T08:00:00Z","status":"supported","locator":"Careers section"}'::jsonb, '00000000-0000-4000-8000-000000000005', '00000000-0000-4000-8000-000000000004', 'supported', '2026-12-10T08:00:00Z', 'Careers section')
on conflict (id) do nothing;

insert into hiring.recruitment_routes (id, payload, company_id, job_id, primary_evidence, route_type, url)
values ('00000000-0000-4000-8000-000000000007', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000007","company_id":"00000000-0000-4000-8000-000000000001","job_id":"00000000-0000-4000-8000-000000000002","route_type":"official_application","url":"https://example.com/careers","evidence":[{"record_id":"00000000-0000-4000-8000-000000000006","source_id":"00000000-0000-4000-8000-000000000004","job_id":"00000000-0000-4000-8000-000000000002"}]}'::jsonb, '00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000006', 'official_application', 'https://example.com/careers')
on conflict (id) do nothing;

insert into hiring.verification_results (id, payload, route_id, observed_at, provenance, ownership, relevance, freshness, deliverability)
values ('00000000-0000-4000-8000-000000000008', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000008","route_id":"00000000-0000-4000-8000-000000000007","observed_at":"2026-12-10T08:00:00Z","deliverability":{"status":"unknown"}}'::jsonb, '00000000-0000-4000-8000-000000000007', '2026-12-10T08:00:00Z', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown')
on conflict (id) do nothing;

insert into hiring.research_runs (id, payload, state, created_at, started_at, finished_at)
values ('00000000-0000-4000-8000-000000000009', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000009","request":{"job_input":{"description":"Fictional SOC Analyst"},"budget":{"max_requests":2,"max_sources":1,"max_tokens":100,"max_duration_seconds":10}},"state":"partial","created_at":"2026-12-10T08:00:00Z","started_at":"2026-12-10T08:00:00Z","finished_at":"2026-12-10T08:00:00Z"}'::jsonb, 'partial', '2026-12-10T08:00:00Z', '2026-12-10T08:00:00Z', '2026-12-10T08:00:00Z')
on conflict (id) do nothing;

insert into hiring.reports (id, payload, run_id, job_id, company_id, status, created_at)
values ('00000000-0000-4000-8000-000000000010', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000010","run_id":"00000000-0000-4000-8000-000000000009","status":"partial","job":{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000002","title":"SOC Analyst","source":"ats","company_id":"00000000-0000-4000-8000-000000000001","external_id":"synthetic-local","first_observed_at":"2026-12-10T08:00:00Z"},"company":{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000001","official_name":"Example Technologies","status":"possible"},"recruitment_routes":[{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000007","company_id":"00000000-0000-4000-8000-000000000001","job_id":"00000000-0000-4000-8000-000000000002","route_type":"official_application","url":"https://example.com/careers","evidence":[{"record_id":"00000000-0000-4000-8000-000000000006","source_id":"00000000-0000-4000-8000-000000000004","job_id":"00000000-0000-4000-8000-000000000002"}]}],"verification":[{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000008","route_id":"00000000-0000-4000-8000-000000000007","observed_at":"2026-12-10T08:00:00Z","deliverability":{"status":"unknown"}}],"evidence":[{"record_id":"00000000-0000-4000-8000-000000000006","source_id":"00000000-0000-4000-8000-000000000004","job_id":"00000000-0000-4000-8000-000000000002"}],"limitations":[{"code":"no_public_email","description":"No published recruitment email."}],"created_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000009', '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000001', 'partial', '2026-12-10T08:00:00Z')
on conflict (id) do nothing;

insert into hiring.report_evidence (id, payload, report_id, record_id)
values ('00000000-0000-4000-8000-000000000011', '{"schema_version":"1.0","record_id":"00000000-0000-4000-8000-000000000006","source_id":"00000000-0000-4000-8000-000000000004","job_id":"00000000-0000-4000-8000-000000000002"}'::jsonb, '00000000-0000-4000-8000-000000000010', '00000000-0000-4000-8000-000000000006')
on conflict (id) do nothing;

insert into hiring.report_recruitment_routes (id, payload, report_id, route_id)
values ('00000000-0000-4000-8000-000000000012', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000007","company_id":"00000000-0000-4000-8000-000000000001","job_id":"00000000-0000-4000-8000-000000000002","route_type":"official_application","url":"https://example.com/careers","evidence":[{"record_id":"00000000-0000-4000-8000-000000000006","source_id":"00000000-0000-4000-8000-000000000004","job_id":"00000000-0000-4000-8000-000000000002"}]}'::jsonb, '00000000-0000-4000-8000-000000000010', '00000000-0000-4000-8000-000000000007')
on conflict (id) do nothing;

insert into hiring.outreach_drafts (id, payload, job_id, report_id, revision, status)
values ('00000000-0000-4000-8000-000000000013', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000013","draft_type":"follow_up","job_id":"00000000-0000-4000-8000-000000000002","report_id":"00000000-0000-4000-8000-000000000010","body":"Hello Example Technologies.","created_at":"2026-12-10T08:00:00Z","updated_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000010', '1', 'generated')
on conflict (id) do nothing;

insert into hiring.draft_revisions (id, payload, draft_id, revision)
values ('00000000-0000-4000-8000-000000000014', '{"schema_version":"1.0","draft_id":"00000000-0000-4000-8000-000000000013","revision":1,"body":"Hello Example Technologies.","revised_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000013', '1')
on conflict (id) do nothing;

insert into hiring.applications (id, payload, user_id, job_id, status)
values ('00000000-0000-4000-8000-000000000015', '{"schema_version":"1.0","id":"00000000-0000-4000-8000-000000000015","user_id":"00000000-0000-4000-8000-000000000016","job_id":"00000000-0000-4000-8000-000000000002","status":"applied_manually","created_at":"2026-12-10T08:00:00Z","updated_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000016', '00000000-0000-4000-8000-000000000002', 'applied_manually')
on conflict (id) do nothing;

insert into hiring.application_events (id, payload, application_id, changed_at)
values ('00000000-0000-4000-8000-000000000017', '{"schema_version":"1.0","application_id":"00000000-0000-4000-8000-000000000015","actor_user_id":"00000000-0000-4000-8000-000000000016","previous_status":"saved","status":"applied_manually","changed_at":"2026-12-10T08:00:00Z"}'::jsonb, '00000000-0000-4000-8000-000000000015', '2026-12-10T08:00:00Z')
on conflict (id) do nothing;

commit;
