"""Workflow lifecycle port. Execution and durability belong to later modules."""

from typing import Protocol
from uuid import UUID

from sdk.core.context import ExecutionContext
from sdk.core.interfaces.providers import Provider
from sdk.core.models.research import ResearchRequest, ResearchRun
from sdk.core.results import Result


class WorkflowProvider(Provider, Protocol):
    """Submit, inspect or request cancellation of a research run."""

    async def start(
        self, request: ResearchRequest, context: ExecutionContext
    ) -> ResearchRun: ...
    async def status(
        self, run_id: UUID, context: ExecutionContext
    ) -> ResearchRun | None: ...
    async def cancel(
        self, run_id: UUID, context: ExecutionContext
    ) -> Result[ResearchRun]: ...
    async def retry(
        self, run_id: UUID, context: ExecutionContext
    ) -> Result[ResearchRun]: ...
