"""Typed, bounded synthetic diagnostics with an explicit tool allowlist."""

from collections.abc import Awaitable, Callable
from typing import Literal
from uuid import UUID

from sdk.core.models.base import DomainModel
from sdk.core.models.research import ResearchUsage

FIXTURE = UUID("5185e666-bd25-40e9-a222-dd44492641d0")


class Proposal(DomainModel):
    tool: Literal["read_fixture", "finish", "request_review"]
    resource: UUID


class DiagnosticResult(DomainModel):
    state: Literal[
        "complete",
        "review_required",
        "denied",
        "budget_exhausted",
        "model_unavailable",
        "checkpointed",
    ]
    checkpoints: tuple[str, ...] = ()
    citations: tuple[UUID, ...] = ()
    model_requests: int = 0
    observed_usage: ResearchUsage | None = None


async def diagnostic(
    propose: Callable[[bool], Awaitable[Proposal | None]],
    max_steps: int = 2,
    *,
    checkpoint: DiagnosticResult | None = None,
    pause_after_read: bool = False,
) -> DiagnosticResult:
    if checkpoint and checkpoint.state != "checkpointed":
        return checkpoint
    read = checkpoint is not None
    previous_calls = checkpoint.model_requests if checkpoint else 0
    steps = max(0, min(max_steps, 2 - previous_calls))
    for step in range(steps):
        proposal = await propose(read)
        calls = previous_calls + step + 1
        checkpoints = ("fixture_read",) if read else ()
        if proposal is None:
            return DiagnosticResult(
                state="model_unavailable", checkpoints=checkpoints, model_requests=calls
            )
        if proposal.resource != FIXTURE:
            return DiagnosticResult(
                state="denied", checkpoints=checkpoints, model_requests=calls
            )
        if proposal.tool == "request_review":
            return DiagnosticResult(
                state="review_required", checkpoints=checkpoints, model_requests=calls
            )
        if proposal.tool == "finish" and read:
            return DiagnosticResult(
                state="complete",
                checkpoints=checkpoints,
                citations=(FIXTURE,),
                model_requests=calls,
            )
        if proposal.tool == "read_fixture" and not read:
            read = True
            if pause_after_read:
                return DiagnosticResult(
                    state="checkpointed",
                    checkpoints=("fixture_read",),
                    model_requests=calls,
                )
        else:
            return DiagnosticResult(
                state="denied", checkpoints=checkpoints, model_requests=calls
            )
    return DiagnosticResult(
        state="budget_exhausted",
        checkpoints=("fixture_read",) if read else (),
        model_requests=previous_calls + steps,
    )
