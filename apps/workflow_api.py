"""Token-gated diagnostics. No generic task execution endpoint."""

from datetime import datetime
from hmac import compare_digest
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from apps.config import Settings
from apps.workflow_service import WorkflowConflict, WorkflowService
from sdk.core.errors import RepositoryError, ResourceNotFoundError
from sdk.workflows.models import (
    DiagnosticInput,
    Key,
    WorkflowEvent,
    WorkflowProgress,
    WorkflowRun,
)

OWNER = UUID("b89e62fb-5dc2-4b43-978d-05f887ba5780")
router = APIRouter(prefix="/v1/workflows", tags=["workflow"])


def authorized_service(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> WorkflowService:
    settings: Settings = request.app.state.settings
    token = settings.workflow.workflow_admin_token.get_secret_value()
    if (
        settings.supabase.auth_enabled
        or not settings.workflow.worker_enabled
        or settings.app_env not in {"development", "testing"}
        or len(token) < 32
    ):
        raise HTTPException(404)
    if not compare_digest((authorization or "").encode(), f"Bearer {token}".encode()):
        raise HTTPException(401)
    return WorkflowService(request.app.state.database, settings)


AdminService = Annotated[WorkflowService, Depends(authorized_service)]


@router.post("/diagnostic", status_code=202)
async def submit(
    data: DiagnosticInput,
    service: AdminService,
    idempotency_key: Annotated[Key, Header()],
    priority: Annotated[int, Query(ge=-10, le=10)] = 0,
    scheduled_at: datetime | None = None,
) -> WorkflowRun:
    try:
        return await service.submit(
            OWNER, data, idempotency_key, priority=priority, scheduled_at=scheduled_at
        )
    except WorkflowConflict:
        raise HTTPException(409) from None
    except RepositoryError:
        raise HTTPException(503) from None


@router.get("/{run_id}")
async def status(run_id: UUID, service: AdminService) -> WorkflowRun:
    try:
        return await service.get_status(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None


@router.get("/{run_id}/progress")
async def progress(run_id: UUID, service: AdminService) -> WorkflowProgress:
    try:
        return await service.get_progress(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None


@router.get("/{run_id}/events")
async def events(run_id: UUID, service: AdminService) -> tuple[WorkflowEvent, ...]:
    try:
        return await service.get_history(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None


@router.post("/{run_id}/cancel", status_code=202)
async def cancel(run_id: UUID, service: AdminService) -> WorkflowRun:
    try:
        return await service.cancel(OWNER, run_id)
    except ResourceNotFoundError:
        raise HTTPException(404) from None
