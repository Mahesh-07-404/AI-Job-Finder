"""Transactions for owner-scoped draft history and manual application details."""

from uuid import UUID

from database.workflows import WorkflowRecords
from sdk.application_management import ApplicationDetails, DraftVersion
from sdk.core.models.applications import ApplicationRecord, ApplicationStatusChange
from sdk.core.models.jobs import JobPosting
from sdk.core.models.outreach import OutreachDraft


class ApplicationManagement:
    def __init__(self, repo: WorkflowRecords) -> None:
        self.repo = repo

    async def scope(self, owner: UUID) -> None:
        await self.repo.rows(
            "select set_config('hiring.application_owner', :owner, true)",
            owner=str(owner),
        )

    async def application(
        self, identifier: UUID, *, lock: bool = False
    ) -> ApplicationRecord | None:
        sql = "select payload from hiring.applications where id=:id"
        if lock:
            sql += " for update"
        rows = await self.repo.rows(sql, id=identifier)
        return ApplicationRecord.model_validate(rows[0]["payload"]) if rows else None

    async def details(self, identifier: UUID) -> ApplicationDetails:
        rows = await self.repo.rows(
            "select payload from hiring.application_details where application_id=:id",
            id=identifier,
        )
        return (
            ApplicationDetails.model_validate(rows[0]["payload"])
            if rows
            else ApplicationDetails()
        )

    async def set_details(self, identifier: UUID, details: ApplicationDetails) -> None:
        await self.repo.rows(
            "insert into hiring.application_details(application_id,payload) "
            "values (:id,cast(:payload as jsonb)) "
            "on conflict(application_id) do update set payload=excluded.payload",
            id=identifier,
            payload=details.model_dump_json(),
        )

    async def events(self, identifier: UUID) -> tuple[ApplicationStatusChange, ...]:
        rows = await self.repo.rows(
            "select payload from hiring.application_events where application_id=:id "
            "order by changed_at,id limit 100",
            id=identifier,
        )
        return tuple(
            ApplicationStatusChange.model_validate(row["payload"]) for row in rows
        )

    async def versions(
        self,
        draft: OutreachDraft,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[DraftVersion, ...]:
        rows = await self.repo.rows(
            "select payload from (select revision,payload "
            "from hiring.managed_draft_revisions where draft_id=:id "
            "union all select 1,cast(:original as jsonb)) as versions "
            "order by revision desc limit :limit offset :offset",
            id=draft.id,
            limit=limit,
            offset=offset,
            original=DraftVersion(draft=draft).model_dump_json(),
        )
        return tuple(DraftVersion.model_validate(row["payload"]) for row in rows)

    async def add_version(self, value: DraftVersion) -> None:
        await self.repo.rows(
            "insert into hiring.managed_draft_revisions(draft_id,revision,payload) "
            "values(:id,:revision,cast(:payload as jsonb))",
            id=value.draft.id,
            revision=value.draft.revision,
            payload=value.model_dump_json(),
        )


async def public_listing(repo: WorkflowRecords, job_id: UUID) -> JobPosting | None:
    rows = await repo.rows(
        "select j.id, e.payload->>'excerpt' as title, "
        "e.payload->>'observed_at' as first_observed_at "
        "from hiring.jobs j join hiring.evidence_claims c "
        "on c.subject_id=j.id and c.job_id=j.id "
        "join hiring.evidence_records e on e.claim_id=c.id "
        "where j.id=:job and e.payload->>'locator' like :locator "
        "and e.payload->'source'->>'url' like "
        "'https://boards-api.greenhouse.io/v1/boards/%/jobs' "
        "and e.payload->>'status'='supported' and e.payload->>'excerpt' is not null "
        "order by e.observed_at desc,e.id limit 1",
        job=job_id,
        locator="greenhouse:jobs:%:title",
    )
    return JobPosting.model_validate(dict(rows[0])) if rows else None
