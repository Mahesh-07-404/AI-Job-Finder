-- Preserve the former outbox for reconciliation and restore current tickets from durable state.
create table hiring.workflow_queue (
    id uuid primary key,
    run_id uuid not null references hiring.workflow_runs(id),
    step_id text not null,
    available_at timestamptz not null,
    priority integer not null default 0 check (priority between -10 and 10),
    status text not null default 'queued' check (status in ('queued','retired'))
);
create index workflow_queue_ready
    on hiring.workflow_queue(priority desc, available_at, id) where status='queued';
create unique index workflow_queue_current_step
    on hiring.workflow_queue(run_id,step_id) where status='queued';

insert into hiring.workflow_queue(id,run_id,step_id,available_at)
select (task->>'ticket')::uuid, r.id, task->>'step_id',
    coalesce((task->>'available_at')::timestamptz, o.available_at, r.created_at)
from hiring.workflow_runs r
cross join lateral jsonb_array_elements(r.payload->'tasks') task
left join hiring.workflow_outbox o on o.id=(task->>'ticket')::uuid
where r.state in ('queued','running','retry_pending')
    and task->>'state'='queued' and task->>'ticket' is not null;

create table hiring.workflow_schedules (
    id text primary key,
    next_at timestamptz not null
);
insert into hiring.workflow_schedules values ('maintenance', '-infinity');
grant select, insert, update on hiring.workflow_queue to hiring_runtime;
grant select, update on hiring.workflow_schedules to hiring_runtime;
revoke insert, update on hiring.workflow_outbox from hiring_runtime;
