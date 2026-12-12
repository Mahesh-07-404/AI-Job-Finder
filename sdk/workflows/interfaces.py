"""Application workflow port without queue transport types."""

from typing import Protocol
from uuid import UUID

from sdk.workflows.models import (
    DiagnosticInput,
    WorkflowEvent,
    WorkflowProgress,
    WorkflowRun,
)


class DiagnosticWorkflows(Protocol):
    async def submit(
        self, owner: UUID, payload: DiagnosticInput, key: str
    ) -> WorkflowRun: ...
    async def get_status(self, owner: UUID, run_id: UUID) -> WorkflowRun: ...
    async def get_progress(self, owner: UUID, run_id: UUID) -> WorkflowProgress: ...
    async def cancel(self, owner: UUID, run_id: UUID) -> WorkflowRun: ...
    async def retry(self, owner: UUID, run_id: UUID) -> WorkflowRun: ...
    async def list_runs(self, owner: UUID) -> tuple[WorkflowRun, ...]: ...
    async def get_history(
        self, owner: UUID, run_id: UUID
    ) -> tuple[WorkflowEvent, ...]: ...
