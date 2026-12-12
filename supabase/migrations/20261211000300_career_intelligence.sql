create table hiring.career_profiles (
    id uuid primary key,
    owner_id uuid not null,
    payload jsonb not null,
    unique (id, owner_id)
);

create table hiring.career_artifacts (
    id uuid primary key,
    owner_id uuid not null,
    profile_id uuid not null,
    kind text not null check (kind in ('match', 'draft', 'resume_review', 'discovery')),
    payload jsonb not null,
    foreign key (profile_id, owner_id)
        references hiring.career_profiles(id, owner_id) on delete cascade
);

create table hiring.career_alerts (
    owner_id uuid not null,
    profile_id uuid not null,
    job_id uuid not null references hiring.jobs(id),
    created_at timestamptz not null,
    read_at timestamptz,
    primary key (owner_id, profile_id, job_id),
    foreign key (profile_id, owner_id)
        references hiring.career_profiles(id, owner_id) on delete cascade
);

alter table hiring.career_profiles enable row level security;
alter table hiring.career_artifacts enable row level security;
alter table hiring.career_alerts enable row level security;

create policy career_profile_owner on hiring.career_profiles to hiring_runtime
    using (owner_id::text = current_setting('hiring.career_owner', true))
    with check (owner_id::text = current_setting('hiring.career_owner', true));
create policy career_artifact_owner on hiring.career_artifacts to hiring_runtime
    using (owner_id::text = current_setting('hiring.career_owner', true))
    with check (owner_id::text = current_setting('hiring.career_owner', true));
create policy career_alert_owner on hiring.career_alerts to hiring_runtime
    using (owner_id::text = current_setting('hiring.career_owner', true))
    with check (owner_id::text = current_setting('hiring.career_owner', true));

grant select, insert, update, delete on hiring.career_profiles to hiring_runtime;
grant select, insert on hiring.career_artifacts to hiring_runtime;
grant select, insert, update (read_at) on hiring.career_alerts to hiring_runtime;
