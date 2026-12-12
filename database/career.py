"""Owner-scoped career profile, artifact and alert persistence."""

from datetime import datetime
from uuid import UUID

from database.workflows import WorkflowRecords
from sdk.career import CandidateRecord, CareerArtifact
from sdk.core.models.base import DomainModel


class Alert(DomainModel):
    profile_id: UUID
    job_id: UUID
    created_at: datetime
    read_at: datetime | None = None


class CareerRecords:
    def __init__(self, repo: WorkflowRecords) -> None:
        self.repo = repo

    async def scope(self, owner: UUID) -> None:
        await self.repo.rows(
            "select set_config('hiring.career_owner', :owner, true)", owner=str(owner)
        )

    async def profile(
        self, identifier: UUID, *, lock: bool = False
    ) -> CandidateRecord | None:
        query = "select payload from hiring.career_profiles where id=:id"
        if lock:
            query += " for update"
        rows = await self.repo.rows(query, id=identifier)
        return CandidateRecord.model_validate(rows[0]["payload"]) if rows else None

    async def update(self, owner: UUID, record: CandidateRecord) -> bool:
        rows = await self.repo.rows(
            "insert into hiring.career_profiles(id,owner_id,payload) "
            "values (:id,:owner,cast(:payload as jsonb)) "
            "on conflict(id) do update set payload=excluded.payload "
            "where career_profiles.owner_id=excluded.owner_id returning id",
            id=record.profile.id,
            owner=owner,
            payload=record.model_dump_json(),
        )
        return bool(rows)

    async def remove(self, identifier: UUID) -> bool:
        return bool(
            await self.repo.rows(
                "delete from hiring.career_profiles where id=:id returning id",
                id=identifier,
            )
        )

    async def store(
        self, owner: UUID, identifier: UUID, artifact: CareerArtifact
    ) -> None:
        await self.repo.rows(
            "insert into hiring.career_artifacts(id,owner_id,profile_id,kind,payload) "
            "values (:id,:owner,:profile,:kind,cast(:payload as jsonb))",
            id=identifier,
            owner=owner,
            profile=artifact.profile_id,
            kind=artifact.kind,
            payload=artifact.model_dump_json(),
        )

    async def artifact(self, identifier: UUID) -> CareerArtifact | None:
        rows = await self.repo.rows(
            "select payload from hiring.career_artifacts where id=:id", id=identifier
        )
        return CareerArtifact.model_validate(rows[0]["payload"]) if rows else None

    async def scheduled(self) -> tuple[UUID, ...]:
        rows = await self.repo.rows(
            "select id from hiring.career_profiles "
            "where payload->>'scheduled_discovery'='true' order by id limit 10"
        )
        return tuple(row["id"] for row in rows)

    async def notify(
        self, owner: UUID, profile: UUID, job: UUID, now: datetime
    ) -> None:
        await self.repo.rows(
            "insert into hiring.career_alerts(owner_id,profile_id,job_id,created_at) "
            "values (:owner,:profile,:job,:now) on conflict do nothing",
            owner=owner,
            profile=profile,
            job=job,
            now=now,
        )

    async def alerts(self, profile: UUID) -> tuple[Alert, ...]:
        rows = await self.repo.rows(
            "select profile_id,job_id,created_at,read_at from hiring.career_alerts "
            "where profile_id=:profile order by created_at desc,job_id limit 50",
            profile=profile,
        )
        return tuple(Alert.model_validate(dict(row)) for row in rows)

    async def read_alert(self, profile: UUID, job: UUID, now: datetime) -> bool:
        return bool(
            await self.repo.rows(
                "update hiring.career_alerts set read_at=coalesce(read_at,:now) "
                "where profile_id=:profile and job_id=:job returning job_id",
                profile=profile,
                job=job,
                now=now,
            )
        )
