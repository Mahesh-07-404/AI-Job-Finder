create table hiring.workflow_runs (
    id uuid primary key,
    owner_id uuid not null,
    definition text not null,
    idempotency_key text not null,
    state text not null check (state in ('queued','running','retry_pending','cancellation_requested','completed','partial','failed','cancelled','timed_out')),
    created_at timestamptz not null,
    deadline timestamptz not null,
    parent_id uuid references hiring.workflow_runs(id),
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    unique (owner_id, definition, idempotency_key)
);
create unique index workflow_single_replay on hiring.workflow_runs(parent_id) where parent_id is not null;
create index workflow_owner_created on hiring.workflow_runs(owner_id,created_at desc);
create index workflow_active_deadline on hiring.workflow_runs(deadline)
    where state in ('queued','running','retry_pending','cancellation_requested');

create table hiring.workflow_events (
    sequence bigint generated always as identity primary key,
    run_id uuid not null references hiring.workflow_runs(id),
    event_id uuid not null unique,
    payload jsonb not null
);
create index workflow_events_run on hiring.workflow_events(run_id,sequence);

create table hiring.workflow_outbox (
    id uuid primary key,
    run_id uuid not null references hiring.workflow_runs(id),
    step_id text not null,
    available_at timestamptz not null,
    fence uuid,
    lease_until timestamptz,
    attempts integer not null default 0 check (attempts between 0 and 6),
    status text not null default 'pending' check (status in ('pending','publishing','published','failed'))
);
create index workflow_outbox_pending on hiring.workflow_outbox(available_at)
    where status in ('pending','publishing');

create table hiring.workflow_failures (
    id uuid primary key,
    run_id uuid not null references hiring.workflow_runs(id),
    step_id text not null,
    attempt integer not null,
    correlation_id uuid not null,
    occurred_at timestamptz not null,
    retry_eligible boolean not null,
    error_code text not null,
    unique (run_id,step_id)
);

create table hiring.workflow_worker_heartbeat (
    id text primary key,
    observed_at timestamptz not null
);
grant select, insert, update on hiring.workflow_runs, hiring.workflow_outbox, hiring.workflow_worker_heartbeat to hiring_runtime;
grant select, insert on hiring.workflow_events, hiring.workflow_failures to hiring_runtime;
grant usage on sequence hiring.workflow_events_sequence_seq to hiring_runtime;
