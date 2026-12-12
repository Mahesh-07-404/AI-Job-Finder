-- Enforce basic evidence linkage even for SQL clients outside repositories.
alter table hiring.recruitment_routes add constraint route_publication_required
    check (email is null or (payload->>'publication') is not distinct from 'published_for_recruitment');

create function hiring.require_supported_evidence() returns trigger
language plpgsql set search_path = pg_catalog, hiring as $$
declare
    cited uuid;
    expected_job uuid;
begin
    if TG_TABLE_NAME = 'recruitment_routes' then
        cited := new.primary_evidence;
        if new.route_type = 'vacancy_designated_contact' then
            expected_job := new.job_id;
            if expected_job is null then
                raise check_violation using message = 'A vacancy contact requires a job';
            end if;
        end if;
    elsif new.responsibility in ('confirmed_vacancy_recruiter', 'confirmed_vacancy_hiring_manager') then
        cited := new.evidence_id;
        expected_job := new.job_id;
    else
        return new;
    end if;
    if not exists (
        select 1 from hiring.evidence_records r join hiring.evidence_claims c on c.id = r.claim_id
        where r.id = cited and r.status = 'supported'
          and (expected_job is null or c.job_id = expected_job)
    ) then
        raise check_violation using message = 'Supported and scoped evidence is required';
    end if;
    return new;
end $$;

revoke all on function hiring.require_supported_evidence() from public;
grant execute on function hiring.require_supported_evidence() to hiring_runtime;
create trigger route_evidence_guard before insert or update on hiring.recruitment_routes
    for each row execute function hiring.require_supported_evidence();
create trigger relationship_evidence_guard before insert on hiring.hiring_relationships
    for each row execute function hiring.require_supported_evidence();
