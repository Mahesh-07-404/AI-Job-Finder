"""Append-oriented audit persistence shared by application transactions."""

import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from sdk.observability.audit import AuditEvent


async def insert_audit(connection: AsyncConnection, event: AuditEvent) -> None:
    """Append one redacted audit event inside the caller's transaction."""
    await connection.execute(
        text(
            "insert into hiring.audit_events "
            "(id,event_version,occurred_at,action,outcome,actor_ref,target_ref,"
            "correlation_id,metadata) values "
            "(:id,:version,:at,:action,:outcome,:actor,:target,:correlation,"
            "cast(:metadata as jsonb))"
        ),
        {
            "id": event.id,
            "version": event.event_version,
            "at": event.occurred_at,
            "action": event.action,
            "outcome": event.outcome.value,
            "actor": event.actor_ref,
            "target": event.target_ref,
            "correlation": event.correlation_id,
            "metadata": json.dumps(event.metadata, ensure_ascii=False, default=str),
        },
    )
