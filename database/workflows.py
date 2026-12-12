"""Transaction primitives for the PostgreSQL workflow aggregate and queue."""

from collections.abc import Mapping
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncConnection

from database.audit import insert_audit
from sdk.observability.audit import AuditEvent
from sdk.workflows.models import (
    State,
    TaskRequest,
    WorkflowEvent,
    WorkflowRun,
)


class WorkflowRecords:
    def __init__(self, connection: AsyncConnection) -> None:
        self.connection = connection

    async def rows(self, sql: str, **params: object) -> tuple[RowMapping, ...]:
        result = await self.connection.execute(text(sql), params)
        return tuple(result.mappings()) if result.returns_rows else ()

    async def lock_scheduler(self) -> bool:
        rows = await self.rows("select pg_try_advisory_xact_lock(17612450) as locked")
        return rows[0]["locked"] is True

    async def get(self, run_id: UUID, *, locked: bool = False) -> WorkflowRun | None:
        stmt = "select payload from hiring.workflow_runs where id=:id"
        if locked:
            stmt += " for update"
        rows = await self.rows(stmt, id=run_id)
        return WorkflowRun.model_validate(rows[0]["payload"]) if rows else None

    async def scoped_key(
        self, owner: UUID, definition: str, key: str
    ) -> WorkflowRun | None:
        rows = await self.rows(
            "select payload from hiring.workflow_runs "
            "where owner_id=:owner and definition=:definition and idempotency_key=:key",
            owner=owner,
            definition=definition,
            key=key,
        )
        return WorkflowRun.model_validate(rows[0]["payload"]) if rows else None

    async def add(self, run: WorkflowRun, traceparent: str | None = None) -> bool:
        rows = await self.rows(
            "insert into hiring.workflow_runs "
            "(id,owner_id,definition,idempotency_key,state,"
            "created_at,deadline,parent_id,payload,traceparent) "
            "values "
            "(:id,:owner,:definition,:key,:state,"
            ":created,:deadline,:parent,cast(:payload "
            "as jsonb),:traceparent) "
            "on conflict do nothing returning id",
            id=run.id,
            owner=run.owner_id,
            definition=run.definition.name,
            key=run.key,
            state=run.state,
            created=run.created_at,
            deadline=run.deadline,
            parent=run.parent_id,
            traceparent=traceparent,
            payload=run.model_dump_json(),
        )
        return bool(rows)

    async def save(self, run: WorkflowRun) -> None:
        await self.rows(
            "update hiring.workflow_runs set state=:state,payload=cast(:payload as "
            "jsonb) where id=:id",
            id=run.id,
            state=run.state,
            payload=run.model_dump_json(),
        )

    async def record(self, run: WorkflowRun, event: WorkflowEvent) -> None:
        await self.rows(
            "insert into hiring.workflow_events (run_id,event_id,payload) values "
            "(:id,:event,cast(:payload as jsonb))",
            id=run.id,
            event=event.id,
            payload=event.model_dump_json(),
        )

    async def enqueue(self, request: TaskRequest, at: datetime, priority: int) -> None:
        await self.rows(
            "insert into hiring.workflow_queue "
            "(id,run_id,step_id,available_at,priority) "
            "values (:id,:run,:step,:at,:priority)",
            id=request.ticket,
            run=request.run_id,
            step=request.step_id,
            at=at,
            priority=priority,
        )

    async def next_task(
        self, now: datetime, capacity: bool, ticket: UUID | None
    ) -> TaskRequest | None:
        rows = await self.rows(
            "select q.id,q.run_id,q.step_id,r.traceparent "
            "from hiring.workflow_queue q join hiring.workflow_runs r on r.id=q.run_id "
            "where q.status='queued' and q.available_at<=:now and r.deadline>:now "
            "and (r.state='running' or "
            "(:capacity and r.state in ('queued','retry_pending'))) "
            "and (cast(:ticket as uuid) is null or q.id=:ticket) "
            "order by q.priority desc,q.available_at,q.id limit 1 "
            "for update of q skip locked",
            now=now,
            capacity=capacity,
            ticket=ticket,
        )
        if not rows:
            return None
        row = rows[0]
        return TaskRequest(
            run_id=row["run_id"],
            step_id=row["step_id"],
            ticket=row["id"],
            traceparent=row["traceparent"],
        )

    async def retire_ticket(self, ticket: UUID) -> None:
        await self.rows(
            "update hiring.workflow_queue set status='retired' where id=:id", id=ticket
        )

    async def maintenance_due(self, now: datetime, next_at: datetime) -> bool:
        rows = await self.rows(
            "with due as (select id from hiring.workflow_schedules where "
            "id='maintenance' and next_at<=:now for update skip locked) "
            "update hiring.workflow_schedules s set next_at=:next_at from due "
            "where s.id=due.id returning s.id",
            now=now,
            next_at=next_at,
        )
        return bool(rows)

    async def active(self) -> tuple[WorkflowRun, ...]:
        rows = await self.rows(
            "select payload from hiring.workflow_runs where state in "
            "('queued','running','retry_pending','cancellation_requested') "
            "order by deadline,id limit 128 for update skip locked"
        )
        return tuple(WorkflowRun.model_validate(row["payload"]) for row in rows)

    async def active_count(self, states: tuple[State, ...]) -> int:
        rows = await self.rows(
            "select count(*) as total from hiring.workflow_runs where "
            "state=any(:states)",
            states=[state.value for state in states],
        )
        return int(rows[0]["total"])

    async def list_owner(self, owner: UUID) -> tuple[WorkflowRun, ...]:
        rows = await self.rows(
            "select payload from hiring.workflow_runs where owner_id=:owner "
            "order by created_at desc,id desc limit 50",
            owner=owner,
        )
        return tuple(WorkflowRun.model_validate(row["payload"]) for row in rows)

    async def history(self, run_id: UUID) -> tuple[WorkflowEvent, ...]:
        rows = await self.rows(
            "select payload from hiring.workflow_events where run_id=:id order by "
            "sequence",
            id=run_id,
        )
        return tuple(WorkflowEvent.model_validate(row["payload"]) for row in rows)

    async def failure(
        self,
        run: WorkflowRun,
        step: str,
        attempt: int,
        code: str,
        now: datetime,
        eligible: bool,
    ) -> None:
        await self.rows(
            "insert into hiring.workflow_failures "
            "(id,run_id,step_id,attempt,correlation_id,"
            "occurred_at,retry_eligible,error_code) "
            "values (:id,:run,:step,:attempt,:correlation,:at,:eligible,:code) "
            "on conflict (run_id,step_id) do nothing",
            id=uuid4(),
            run=run.id,
            step=step,
            attempt=attempt,
            correlation=run.correlation_id,
            at=now,
            eligible=eligible,
            code=code,
        )

    async def failures(self, owner: UUID) -> tuple[Mapping[str, object], ...]:
        rows = await self.rows(
            "select "
            "f.run_id,f.step_id,f.attempt,f.error_code,f.occurred_at,f.retry_eligible "
            "from hiring.workflow_failures f join hiring.workflow_runs r on "
            "r.id=f.run_id "
            "where r.owner_id=:owner order by f.occurred_at desc limit 50",
            owner=owner,
        )
        return tuple(dict(row) for row in rows)

    async def heartbeat(self, now: datetime) -> None:
        await self.rows(
            "insert into hiring.workflow_worker_heartbeat(id,observed_at) values "
            "('workflow',:at) "
            "on conflict (id) do update set observed_at=excluded.observed_at",
            at=now,
        )

    async def diagnostics(self, since: datetime) -> dict[str, int | bool]:
        rows = await self.rows(
            "select exists (select 1 from hiring.workflow_worker_heartbeat where "
            "observed_at>=:since) as recent,"
            " (select count(*) from hiring.workflow_queue where status='queued' "
            ") as pending,"
            " (select count(*) from hiring.workflow_failures) as failed",
            since=since,
        )
        return {
            "worker_recent": bool(rows[0]["recent"]),
            "queue_depth": int(rows[0]["pending"]),
            "failed_tasks": int(rows[0]["failed"]),
        }

    async def audit(self, event: AuditEvent) -> None:
        await insert_audit(self.connection, event)

    async def global_active_count(self) -> int:
        rows = await self.rows(
            "select count(*) as total from hiring.workflow_runs where state in "
            "('queued','running','retry_pending','cancellation_requested')"
        )
        return int(rows[0]["total"])

    async def recent_audit_count(self, since: datetime) -> int:
        rows = await self.rows(
            "select count(*) as total from hiring.audit_events "
            "where occurred_at>=:since",
            since=since,
        )
        return int(rows[0]["total"])
