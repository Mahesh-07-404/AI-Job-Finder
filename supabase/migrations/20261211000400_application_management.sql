alter table hiring.applications enable row level security;
alter table hiring.application_events enable row level security;

create policy application_owner on hiring.applications to hiring_runtime
    using (user_id::text = current_setting('hiring.application_owner', true))
    with check (user_id::text = current_setting('hiring.application_owner', true));
create policy application_event_owner on hiring.application_events to hiring_runtime
    using (exists (select 1 from hiring.applications a where a.id=application_id))
    with check (exists (select 1 from hiring.applications a where a.id=application_id));

create table hiring.application_details (
    application_id uuid primary key references hiring.applications(id) on delete cascade,
    payload jsonb not null
);

create table hiring.managed_draft_revisions (
    draft_id uuid not null references hiring.career_artifacts(id) on delete cascade,
    revision integer not null check (revision > 0),
    payload jsonb not null,
    primary key (draft_id, revision)
);

alter table hiring.application_details enable row level security;
alter table hiring.managed_draft_revisions enable row level security;
create policy application_details_owner on hiring.application_details to hiring_runtime
    using (exists (select 1 from hiring.applications a where a.id=application_id))
    with check (exists (select 1 from hiring.applications a where a.id=application_id));
create policy managed_draft_owner on hiring.managed_draft_revisions to hiring_runtime
    using (exists (select 1 from hiring.career_artifacts a where a.id=draft_id))
    with check (exists (select 1 from hiring.career_artifacts a where a.id=draft_id));

grant select, insert, update on hiring.application_details to hiring_runtime;
grant select, insert on hiring.managed_draft_revisions to hiring_runtime;
