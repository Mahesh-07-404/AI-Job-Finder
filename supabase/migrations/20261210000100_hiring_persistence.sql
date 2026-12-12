create schema hiring;
revoke all on schema hiring from public;
do $$ begin
    if not exists (select 1 from pg_roles where rolname = 'hiring_runtime') then
        create role hiring_runtime nologin nosuperuser nobypassrls;
    end if;
    if exists (select 1 from pg_roles where rolname = 'hiring_runtime'
               and (rolsuper or rolbypassrls or rolcanlogin)) then
        raise exception 'Unsafe hiring_runtime role';
    end if;
end $$;
grant usage on schema hiring to hiring_runtime;
alter default privileges in schema hiring revoke all on tables from public;

create table hiring.companies (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    normalized_name text not null
);
grant select, insert, update on hiring.companies to hiring_runtime;
create index companies_normalized_name_idx on hiring.companies (normalized_name);

create table hiring.company_domains (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    company_id uuid not null references hiring.companies(id) on delete restrict,
    hostname text not null,
    status text not null,
    unique (company_id, hostname)
);
grant select, insert on hiring.company_domains to hiring_runtime;
grant delete on hiring.company_domains to hiring_runtime;
create index company_domains_company_id_idx on hiring.company_domains (company_id);
create index company_domains_hostname_idx on hiring.company_domains (hostname);
create index company_domains_status_idx on hiring.company_domains (status);

create table hiring.jobs (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    company_id uuid references hiring.companies(id) on delete restrict,
    source text not null,
    external_id text,
    canonical_url text,
    status text not null,
    unique (source, external_id),
    unique (canonical_url)
);
grant select, insert, update on hiring.jobs to hiring_runtime;
create index jobs_company_id_idx on hiring.jobs (company_id);
create index jobs_status_idx on hiring.jobs (status);

create table hiring.job_versions (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    job_id uuid not null references hiring.jobs(id) on delete restrict,
    observed_at timestamptz not null
);
grant select, insert on hiring.job_versions to hiring_runtime;
create index job_versions_job_id_idx on hiring.job_versions (job_id);

create table hiring.research_sources (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    url text,
    permission text not null,
    retrieved_at timestamptz not null
);
grant select, insert on hiring.research_sources to hiring_runtime;

create table hiring.evidence_claims (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    subject_id uuid not null,
    category text not null,
    job_id uuid references hiring.jobs(id) on delete restrict
);
grant select, insert on hiring.evidence_claims to hiring_runtime;
create index evidence_claims_job_id_idx on hiring.evidence_claims (job_id);

create table hiring.evidence_records (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    claim_id uuid not null references hiring.evidence_claims(id) on delete restrict,
    source_id uuid not null references hiring.research_sources(id) on delete restrict,
    status text not null,
    observed_at timestamptz not null
);
grant select, insert on hiring.evidence_records to hiring_runtime;
create index evidence_records_claim_id_idx on hiring.evidence_records (claim_id);
create index evidence_records_source_id_idx on hiring.evidence_records (source_id);
create index evidence_records_status_idx on hiring.evidence_records (status);

create table hiring.recruitment_routes (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    company_id uuid not null references hiring.companies(id) on delete restrict,
    job_id uuid references hiring.jobs(id) on delete restrict,
    primary_evidence uuid not null references hiring.evidence_records(id) on delete restrict,
    route_type text not null,
    email text,
    url text,
    check ((email is null) <> (url is null)),
    check (email is null or payload->>'publication' = 'published_for_recruitment')
);
grant select, insert, update on hiring.recruitment_routes to hiring_runtime;
create index recruitment_routes_company_id_idx on hiring.recruitment_routes (company_id);
create index recruitment_routes_job_id_idx on hiring.recruitment_routes (job_id);
create index recruitment_routes_primary_evidence_idx on hiring.recruitment_routes (primary_evidence);

create table hiring.verification_results (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    route_id uuid not null references hiring.recruitment_routes(id) on delete restrict,
    observed_at timestamptz not null,
    provenance text not null,
    ownership text not null,
    relevance text not null,
    freshness text not null,
    deliverability text not null,
    check (deliverability in ('valid','invalid','accept_all','unknown','not_checked','provider_unavailable'))
);
grant select, insert on hiring.verification_results to hiring_runtime;
create index verification_results_route_id_idx on hiring.verification_results (route_id);

create table hiring.research_runs (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    state text not null,
    idempotency_key text,
    created_at timestamptz not null,
    unique (idempotency_key)
);
grant select, insert, update on hiring.research_runs to hiring_runtime;
create index research_runs_state_idx on hiring.research_runs (state);

create table hiring.reports (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    run_id uuid not null references hiring.research_runs(id) on delete restrict,
    job_id uuid references hiring.jobs(id) on delete restrict,
    company_id uuid references hiring.companies(id) on delete restrict,
    status text not null,
    created_at timestamptz not null
);
grant select, insert on hiring.reports to hiring_runtime;
create index reports_run_id_idx on hiring.reports (run_id);
create index reports_job_id_idx on hiring.reports (job_id);
create index reports_company_id_idx on hiring.reports (company_id);
create index reports_status_idx on hiring.reports (status);

create table hiring.report_evidence (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    report_id uuid not null references hiring.reports(id) on delete restrict,
    record_id uuid not null references hiring.evidence_records(id) on delete restrict,
    unique (report_id, record_id)
);
grant select, insert on hiring.report_evidence to hiring_runtime;
create index report_evidence_report_id_idx on hiring.report_evidence (report_id);
create index report_evidence_record_id_idx on hiring.report_evidence (record_id);

create table hiring.report_recruitment_routes (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    report_id uuid not null references hiring.reports(id) on delete restrict,
    route_id uuid not null references hiring.recruitment_routes(id) on delete restrict,
    unique (report_id, route_id)
);
grant select, insert on hiring.report_recruitment_routes to hiring_runtime;
create index report_recruitment_routes_report_id_idx on hiring.report_recruitment_routes (report_id);
create index report_recruitment_routes_route_id_idx on hiring.report_recruitment_routes (route_id);

create table hiring.hiring_relationships (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    report_id uuid not null references hiring.reports(id) on delete restrict,
    route_id uuid not null references hiring.recruitment_routes(id) on delete restrict,
    job_id uuid references hiring.jobs(id) on delete restrict,
    evidence_id uuid references hiring.evidence_records(id) on delete restrict,
    responsibility text not null,
    check (responsibility not in ('confirmed_vacancy_recruiter', 'confirmed_vacancy_hiring_manager') or (job_id is not null and evidence_id is not null))
);
grant select, insert on hiring.hiring_relationships to hiring_runtime;
create index hiring_relationships_report_id_idx on hiring.hiring_relationships (report_id);
create index hiring_relationships_route_id_idx on hiring.hiring_relationships (route_id);
create index hiring_relationships_job_id_idx on hiring.hiring_relationships (job_id);
create index hiring_relationships_evidence_id_idx on hiring.hiring_relationships (evidence_id);

create table hiring.outreach_drafts (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    job_id uuid references hiring.jobs(id) on delete restrict,
    report_id uuid references hiring.reports(id) on delete restrict,
    route_id uuid references hiring.recruitment_routes(id) on delete restrict,
    revision integer not null,
    status text not null,
    check (revision > 0)
);
grant select, insert, update on hiring.outreach_drafts to hiring_runtime;
create index outreach_drafts_job_id_idx on hiring.outreach_drafts (job_id);
create index outreach_drafts_report_id_idx on hiring.outreach_drafts (report_id);
create index outreach_drafts_route_id_idx on hiring.outreach_drafts (route_id);
create index outreach_drafts_status_idx on hiring.outreach_drafts (status);

create table hiring.draft_revisions (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    draft_id uuid not null references hiring.outreach_drafts(id) on delete restrict,
    revision integer not null,
    unique (draft_id, revision),
    check (revision > 0)
);
grant select, insert on hiring.draft_revisions to hiring_runtime;
create index draft_revisions_draft_id_idx on hiring.draft_revisions (draft_id);

create table hiring.applications (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    user_id uuid not null,
    job_id uuid not null references hiring.jobs(id) on delete restrict,
    status text not null,
    unique (user_id, job_id)
);
grant select, insert, update on hiring.applications to hiring_runtime;
create index applications_user_id_idx on hiring.applications (user_id);
create index applications_job_id_idx on hiring.applications (job_id);
create index applications_status_idx on hiring.applications (status);

create table hiring.application_events (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    application_id uuid not null references hiring.applications(id) on delete restrict,
    changed_at timestamptz not null
);
grant select, insert on hiring.application_events to hiring_runtime;
create index application_events_application_id_idx on hiring.application_events (application_id);

create table hiring.document_assets (
    id uuid primary key,
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    bucket text not null,
    object_key text not null,
    content_hash text not null,
    size_bytes integer not null,
    created_at timestamptz not null,
    unique (bucket, object_key),
    check (size_bytes > 0),
    check (content_hash ~ '^[a-f0-9]{64}$')
);
grant select, insert, update on hiring.document_assets to hiring_runtime;
grant delete on hiring.document_assets to hiring_runtime;

create index verification_route_observed_idx on hiring.verification_results (route_id, observed_at desc);
create unique index verified_evidence_record_source_idx on hiring.evidence_records (id, source_id);
