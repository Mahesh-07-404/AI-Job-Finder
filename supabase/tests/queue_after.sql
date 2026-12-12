do $$
begin
    if (select count(*) from hiring.workflow_queue) <> 1
        or not exists (select 1 from hiring.workflow_queue
            where id='00000000-0000-0000-0000-000000000003' and status='queued')
        or not exists (select 1 from hiring.workflow_outbox
            where id='00000000-0000-0000-0000-000000000003' and status='published')
        or not exists (select 1 from hiring.workflow_runs
            where payload->'tasks'->0->>'attempts'='2'
            and payload->'tasks'->1->>'state'='running')
        or not has_table_privilege('hiring_runtime', 'hiring.workflow_queue', 'insert')
        or has_table_privilege('hiring_runtime', 'hiring.workflow_queue', 'delete')
        or has_table_privilege('hiring_runtime', 'hiring.workflow_outbox', 'update')
        or has_table_privilege('authenticated', 'hiring.workflow_queue', 'select')
    then
        raise exception 'Legacy queue cutover did not preserve current workflow state';
    end if;
end $$;
