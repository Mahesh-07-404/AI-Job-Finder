insert into hiring.workflow_runs
(id,owner_id,definition,idempotency_key,state,created_at,deadline,payload)
values (
    '00000000-0000-0000-0000-000000000001',
    '00000000-0000-0000-0000-000000000002',
    'diagnostic','legacy-cutover','running',now(), now()+interval '1 hour',
    '{"tasks":[
      {"step_id":"validate","state":"queued","ticket":"00000000-0000-0000-0000-000000000003","attempts":2},
      {"step_id":"double","state":"running","ticket":"00000000-0000-0000-0000-000000000004","attempts":1}
    ]}'
);
insert into hiring.workflow_outbox(id,run_id,step_id,available_at,status)
values ('00000000-0000-0000-0000-000000000003',
    '00000000-0000-0000-0000-000000000001','validate',now(),'published');
