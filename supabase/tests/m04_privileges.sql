begin;
do $$
begin
    if has_table_privilege('hiring_runtime', 'hiring.evidence_records', 'UPDATE')
       or has_table_privilege('hiring_runtime', 'hiring.verification_results', 'DELETE')
       or has_schema_privilege('hiring_runtime', 'hiring', 'CREATE')
       or not has_table_privilege('hiring_runtime', 'hiring.research_runs', 'UPDATE') then
        raise exception 'Unexpected runtime privileges';
    end if;
    if exists (
        select 1 from pg_roles r where r.rolname in ('anon', 'authenticated')
        and has_schema_privilege(r.rolname, 'hiring', 'USAGE')
    ) then
        raise exception 'A Supabase browser role can access the private schema';
    end if;
end $$;
do $$
declare
    fixture_id uuid := '00000000-0000-4000-8000-000000000006';
begin
    update hiring.evidence_records set status = 'stale' where id = fixture_id;
    begin
        insert into hiring.recruitment_routes (
            id, payload, company_id, job_id, primary_evidence, route_type, url
        ) values (
            '00000000-0000-4000-8000-000000000099', '{}',
            '00000000-0000-4000-8000-000000000001', null, fixture_id,
            'official_application', 'https://example.com/careers'
        );
        raise exception 'A route accepted stale evidence';
    exception when check_violation then
        null;
    end;
end $$;
select '1..1';
select 'ok 1 - private privileges and evidence guard';
rollback;
