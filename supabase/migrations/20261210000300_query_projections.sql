-- Materialize operationally relevant fields from the initial wire format.
alter table hiring.companies
    add column official_name text,
    add column website text,
    add column careers_url text;
update hiring.companies set
    official_name = payload->>'official_name',
    website = payload->>'website',
    careers_url = payload->>'careers_url';

alter table hiring.jobs
    add column title text,
    add column first_observed_at timestamptz,
    add column last_verified_at timestamptz,
    add column application_url text,
    add column salary_min numeric,
    add column salary_max numeric;
update hiring.jobs set
    title = payload->>'title',
    first_observed_at = (payload->>'first_observed_at')::timestamptz,
    last_verified_at = (payload->>'last_verified_at')::timestamptz,
    application_url = payload->>'official_application_url',
    salary_min = (payload#>>'{salary,minimum}')::numeric,
    salary_max = (payload#>>'{salary,maximum}')::numeric;

alter table hiring.research_sources
    add column content_hash text;
update hiring.research_sources set
    content_hash = payload->>'content_hash';

alter table hiring.evidence_records
    add column locator text,
    add column excerpt text;
update hiring.evidence_records set
    locator = payload->>'locator',
    excerpt = payload->>'excerpt';

alter table hiring.verification_results
    add column provider_id text;
update hiring.verification_results set
    provider_id = payload#>>'{deliverability,provider_id}';

alter table hiring.research_runs
    add column stage text,
    add column started_at timestamptz,
    add column finished_at timestamptz,
    add column estimated_cost numeric;
update hiring.research_runs set
    stage = payload#>>'{progress,stage}',
    started_at = (payload->>'started_at')::timestamptz,
    finished_at = (payload->>'finished_at')::timestamptz,
    estimated_cost = (payload#>>'{progress,usage,estimated_cost}')::numeric;

alter table hiring.reports
    add column estimated_cost numeric;
update hiring.reports set
    estimated_cost = (payload#>>'{usage,estimated_cost}')::numeric;

alter table hiring.jobs alter column title set not null, alter column first_observed_at set not null;
alter table hiring.jobs add constraint salary_order check (salary_min is null or salary_max is null or salary_min <= salary_max);
create index jobs_first_observed_idx on hiring.jobs (first_observed_at desc);
