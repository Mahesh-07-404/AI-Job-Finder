-- M06: append-oriented audit trail. Select and insert only.
create table hiring.audit_events (
    sequence bigint generated always as identity primary key,
    id uuid not null unique,
    event_version integer not null default 1 check (event_version = 1),
    occurred_at timestamptz not null,
    action text not null check (length(action) between 4 and 64),
    outcome text not null check (outcome in ('accepted','succeeded','failed','rejected')),
    actor_ref text,
    target_ref text,
    correlation_id text,
    metadata jsonb not null default '{}'::jsonb
        check (jsonb_typeof(metadata) = 'object')
);
create index audit_events_occurred on hiring.audit_events(occurred_at desc);
create index audit_events_target on hiring.audit_events(target_ref, occurred_at desc)
    where target_ref is not null;
create index audit_events_action on hiring.audit_events(action, occurred_at desc);

grant select, insert on hiring.audit_events to hiring_runtime;
grant usage on sequence hiring.audit_events_sequence_seq to hiring_runtime;

-- Retention is operator-controlled. The runtime role cannot delete audit rows.
comment on table hiring.audit_events is
    'Append-only operational audit trail. Retention is enforced by an operator role.';
