"""Application orchestration for durable, allowlisted workflows."""

from asyncio import ensure_future, gather, timeout, wait
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from random import uniform
from time import perf_counter
from uuid import UUID, uuid4

import httpx
from pydantic import HttpUrl
from sqlalchemy.ext.asyncio import AsyncSession

from apps.config import Settings
from database.career import CareerRecords
from database.connection import Database
from database.job_intelligence import persist_report, save_observation
from database.knowledge import indexed_count, replace_chunks
from database.recruitment_graph import save_graph
from database.repositories import Evidence, Routes, Verification
from database.workflows import WorkflowRecords
from engines.job_intelligence.pipeline import JobPipeline
from engines.research.agent_supervisor import AgentSupervisor
from engines.research.career import CareerService
from engines.research.contact_intelligence import OBJECTIVES as CONTACT_OBJECTIVES
from engines.research.contact_intelligence import ContactIntelligence
from engines.research.hiring import OBJECTIVES, HiringService
from engines.research.recruitment import OBJECTIVES as RECRUITMENT_OBJECTIVES
from engines.research.recruitment import RecruitmentService
from engines.research.service import ResearchService
from providers.jobs.greenhouse_board import GreenhouseBoard, board_endpoint
from providers.jobs.public_ats import SourceUnavailable
from providers.research.model_gateway import ModelGateway, local_model_enabled
from sdk.career import (
    LOCAL_OWNER,
    CareerArtifact,
    DiscoveryResult,
    discover,
    rank_opportunities,
)
from sdk.core import ExecutionContext, ResearchUsage
from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.errors import (
    BudgetExceededError,
    ErrorDetail,
    HiringIntelligenceError,
    ProviderTimeoutError,
    RepositoryError,
    ResourceNotFoundError,
    WorkflowError,
)
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.jobs.report import AnalysisInput
from sdk.jobs.source_sync import SourceSync, source_id
from sdk.observability.audit import (
    AuditAction,
    AuditEvent,
    AuditOutcome,
    audit_event,
    emit_audit,
)
from sdk.observability.context import context_scope, current_context
from sdk.observability.errors import category_for_code
from sdk.observability.logger import get_logger
from sdk.observability.metrics import get_metrics
from sdk.observability.tracing import carrier_headers, span, traced_context
from sdk.research.diagnostic import FIXTURE, diagnostic
from sdk.research.knowledge import IndexBatch, make_chunks
from sdk.research.models import KnowledgeReference, ResearchInput, ResearchReport
from sdk.workflows.budgets import reserve
from sdk.workflows.models import (
    TERMINAL,
    DiagnosticInput,
    State,
    TaskDefinition,
    TaskRequest,
    TaskResult,
    TaskRun,
    TaskState,
    WorkflowEvent,
    WorkflowProgress,
    WorkflowRun,
    WorkflowStep,
    evolve,
    transition,
)
from sdk.workflows.registry import (
    AGENT_DIAGNOSTIC,
    AGENT_RESEARCH,
    CAREER_RESEARCH,
    DIAGNOSTIC,
    JOB_ANALYSIS,
    REGISTRY,
    RESEARCH,
    RegisteredAnalysisTask,
    RegisteredResearchTask,
    RegisteredTask,
    Registry,
)

_DONE = frozenset(
    {TaskState.COMPLETED, TaskState.SKIPPED, TaskState.FAILED, TaskState.CANCELLED}
)
_TERMINAL_STATUS = {
    State.COMPLETED: "completed",
    State.PARTIAL: "partial",
    State.FAILED: "failed",
    State.CANCELLED: "cancelled",
    State.TIMED_OUT: "timed_out",
}


class WorkflowConflict(WorkflowError):
    """Idempotency key conflict, transition conflict or capacity reached."""


@dataclass(frozen=True)
class Claim:
    run: WorkflowRun
    task: TaskRun
    step: WorkflowStep
    timeout_seconds: float
    request: TaskRequest


def _now() -> datetime:
    return datetime.now(UTC)


def _replace_task(run: WorkflowRun, task: TaskRun) -> WorkflowRun:
    return evolve(
        run,
        tasks=tuple(
            task if item.step_id == task.step_id else item for item in run.tasks
        ),
    )


class WorkflowService:
    def __init__(
        self,
        db: Database,
        settings: Settings,
        registry: Registry = REGISTRY,
        clock: Callable[[], datetime] = _now,
        owner_id: UUID = LOCAL_OWNER,
    ) -> None:
        self.db, self.settings, self.registry, self.clock = (
            db,
            settings,
            registry,
            clock,
        )
        self.owner_id = owner_id
        self.log = get_logger("workflow")
        self.job_pipeline = JobPipeline(db, settings)
        self.research = ResearchService(db, settings)
        self.career = CareerService(db, settings, self.research)
        self.hiring = HiringService(db, settings)
        self.recruitment = RecruitmentService(db, settings)
        self.contacts = ContactIntelligence(db, settings, self.recruitment)
        self.supervisor = AgentSupervisor(db, settings, self.contacts)
        self.registry = registry.with_tasks(
            RegisteredAnalysisTask(
                TaskDefinition(
                    name="analyze_job",
                    idempotent=True,
                    timeout_seconds=settings.workflow.job_analysis_timeout_seconds,
                ),
                self._analyze_job,
            ),
            RegisteredResearchTask(
                TaskDefinition(
                    name="run_research", idempotent=True, timeout_seconds=180
                ),
                self._run_research,
            ),
            RegisteredResearchTask(
                TaskDefinition(
                    name="diagnose_fixture", idempotent=True, timeout_seconds=15
                ),
                self._run_research,
            ),
            RegisteredResearchTask(
                TaskDefinition(
                    name="career_research", idempotent=True, timeout_seconds=180
                ),
                self.career.run,
            ),
            *(
                RegisteredResearchTask(
                    TaskDefinition(name=name, idempotent=True), handler
                )
                for name, handler in (
                    ("plan_research", self.supervisor.planning),
                    ("collect_findings", self.supervisor.collection),
                    ("review_findings", self.supervisor.verification),
                    ("report_findings", self.supervisor.report),
                )
            ),
        )

    async def _analyze_job(
        self,
        payload: AnalysisInput,
        _dependencies: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        if context.run_id is None or not self.settings.features.job_analysis:
            raise WorkflowError()
        return TaskResult(
            analysis=await self.job_pipeline.analyze(payload, context.run_id)
        )

    async def _run_research(
        self,
        payload: ResearchInput,
        _dependencies: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        if payload.objective in {"source_sync", "discover_jobs"}:
            return await self._sync_source(payload, context)
        if payload.objective == "agent_diagnostic":
            if (
                not self.settings.features.agent_diagnostic
                or payload.subject_id != FIXTURE
            ):
                raise ResourceNotFoundError()
            model = self.settings.ai
            budget = context.budget
            checkpoint = (
                _dependencies[0].diagnostic_checkpoint if _dependencies else None
            )
            if _dependencies and checkpoint is None:
                raise WorkflowError()
            if local_model_enabled(model):
                if not budget or budget.max_requests < 1 or budget.max_tokens < 1024:
                    raise BudgetExceededError()
                async with httpx.AsyncClient(
                    base_url=str(model.ollama_base_url),
                    trust_env=False,
                ) as client:
                    gateway = ModelGateway(client, model.model or "")
                    output = await diagnostic(
                        gateway.proposal,
                        max_steps=1,
                        checkpoint=checkpoint,
                        pause_after_read=not _dependencies,
                    )
                    if gateway.observed_usage:
                        first = checkpoint.observed_usage if checkpoint else None
                        output = evolve(
                            output,
                            observed_usage=reserve(
                                first or ResearchUsage(), gateway.observed_usage, budget
                            ),
                        )
                    elif checkpoint and checkpoint.observed_usage:
                        output = evolve(
                            output, observed_usage=checkpoint.observed_usage
                        )
            else:
                output = await diagnostic(
                    ModelGateway().proposal,
                    max_steps=1,
                    checkpoint=checkpoint,
                    pause_after_read=not _dependencies,
                )
            if not _dependencies:
                return TaskResult(diagnostic_checkpoint=output)
            return TaskResult(
                research=ResearchReport(
                    status="complete" if output.state == "complete" else "partial",
                    objective=payload.objective,
                    subject_id=payload.subject_id,
                    diagnostic=output,
                )
            )
        if payload.objective in CONTACT_OBJECTIVES:
            return TaskResult(research=await self.contacts.run(payload, context))
        if payload.objective in RECRUITMENT_OBJECTIVES:
            report, publications = await self.recruitment.run(payload, context)
            return TaskResult(research=report, publications=publications)
        if payload.objective not in OBJECTIVES:
            return TaskResult(research=await self.research.run(payload, context))
        if not self.hiring.allowed(payload):
            raise ResourceNotFoundError()
        if payload.objective != "index_document":
            result = await self.hiring.run(payload)
            if (
                payload.objective == "hiring_intelligence"
                and result.classification
                and result.classification.role_family != "unknown"
                and self.settings.features.knowledge_retrieval
                and context.user_id
            ):
                retrieved = await self.hiring.retrieve(
                    context.user_id,
                    result.classification.role_family.replace("_", " "),
                    "lexical",
                )
                result = result.model_copy(
                    update={
                        "knowledge_references": tuple(
                            KnowledgeReference(
                                document_id=item.document_id,
                                chunk_id=item.id,
                                locator=item.locator,
                                content_hash=item.document_hash,
                            )
                            for item in retrieved
                        )
                    }
                )
            if payload.objective == "company_intelligence":
                discovery = ResearchInput(
                    objective="research_company", subject_id=payload.subject_id
                )
                if (
                    self.research.allowed(discovery)
                    and self.settings.security.allow_external_providers
                ):
                    background = await self.research.run(discovery, context)
                    result = result.model_copy(
                        update={
                            "evidence": background.evidence,
                            "search_requests": background.search_requests,
                            "requests_consumed": background.requests_consumed,
                            "candidates_considered": background.candidates_considered,
                            "source_bytes": background.source_bytes,
                        }
                    )
            return TaskResult(research=result)
        provider = self.hiring.embedder()
        max_tokens = context.budget.max_tokens if context.budget else 512
        if context.user_id is None:
            raise ResourceNotFoundError()
        if not payload.force_reindex:
            async with self.db.workflow_transaction() as repo:
                existing = await indexed_count(
                    repo,
                    context.user_id,
                    payload.subject_id,
                    provider.model,
                    max_tokens,
                    self.settings.security.data_retention_days,
                )
            if existing:
                return TaskResult(
                    research=ResearchReport(
                        objective=payload.objective,
                        subject_id=payload.subject_id,
                        status="partial",
                        indexed_chunks=existing,
                        embedding_model=provider.model,
                        limitations=("Reused chunks from the earlier indexing run.",),
                    )
                )
        asset, parsed = await self.research.read_document(payload.subject_id, context)
        chunks = (
            make_chunks(asset.id, asset.content_hash, parsed.sections) if parsed else ()
        )
        remaining = max_tokens
        bounded = []
        for item in chunks:
            if item.tokens > remaining:
                break
            bounded.append(item)
            remaining -= item.tokens
        limits = parsed.limitations if parsed else ("Document parsing failed.",)
        if len(bounded) != len(chunks) or len(chunks) == 100:
            limits += ("Index capacity truncated the available document.",)
        chunks = tuple(bounded)
        vectors: list[tuple[float, ...]] = []
        for offset in range(0, len(chunks), 16):
            batch = tuple(item.text for item in chunks[offset : offset + 16])
            vectors.extend(await provider.embed(batch))
        result = ResearchReport(
            objective=payload.objective,
            subject_id=asset.id,
            status="complete"
            if chunks and parsed and not parsed.limitations
            else "partial",
            indexed_chunks=len(chunks),
            embedding_model=provider.model,
            limitations=limits,
        )
        return TaskResult(
            research=result,
            index_batch=IndexBatch(
                model=provider.model, chunks=chunks, vectors=tuple(vectors)
            )
            if chunks
            else None,
        )

    def _audit(
        self,
        run: WorkflowRun,
        action: AuditAction,
        outcome: AuditOutcome,
        metadata: dict[str, object] | None = None,
    ) -> AuditEvent:
        return audit_event(
            action=action,
            outcome=outcome,
            actor_ref=str(run.owner_id),
            target_ref=str(run.id),
            correlation_id=str(run.correlation_id),
            occurred_at=self.clock(),
            metadata=metadata,
        )

    def _metric_terminal(self, run: WorkflowRun) -> None:
        status = _TERMINAL_STATUS.get(run.state)
        if status is None:
            return
        get_metrics().workflow_terminal(
            run.definition.name,
            status,
            max(0.0, (run.updated_at - run.created_at).total_seconds()),
            category_for_code(run.error.code).value if run.error else "none",
        )

    def _observe_terminal(self, run: WorkflowRun) -> None:
        status = _TERMINAL_STATUS.get(run.state)
        if status is None:
            return
        self._metric_terminal(run)
        self.log.info(
            "workflow.terminal",
            workflow_id=str(run.id),
            workflow_name=run.definition.name,
            status=status,
            error_code=run.error.code.value if run.error else None,
            duration_ms=max(
                0, round((run.updated_at - run.created_at).total_seconds() * 1000)
            ),
        )

    async def _record(
        self,
        repo: WorkflowRecords,
        run: WorkflowRun,
        kind: str,
        at: datetime,
        task: TaskRun | None = None,
        reason: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        await repo.record(
            run,
            WorkflowEvent(
                event_type=kind,
                occurred_at=at,
                correlation_id=run.correlation_id,
                step_id=task.step_id if task else None,
                attempt=task.attempts if task else None,
                reason=reason,
                duration_ms=duration_ms,
            ),
        )

    async def _owned(
        self,
        repo: WorkflowRecords,
        owner: UUID,
        run_id: UUID,
        *,
        locked: bool = False,
    ) -> WorkflowRun:
        run = await repo.get(run_id, locked=locked)
        if run is None or run.owner_id != owner:
            raise ResourceNotFoundError()
        return run

    def source_boards(self) -> dict[UUID, str]:
        if not (
            self.settings.features.job_source_sync
            and self.settings.security.allow_external_providers
        ):
            return {}
        return {
            source_id(board): board
            for board in self.settings.workflow.job_approved_greenhouse_boards
        }

    async def _sync_source(
        self, request: ResearchInput, context: ExecutionContext
    ) -> TaskResult:
        from httpx import HTTPError

        board = self.source_boards().get(request.subject_id)
        if board is None or context.budget is None:
            raise ResourceNotFoundError()
        if request.objective == "discover_jobs":
            if request.candidate_id is None or context.user_id is None:
                raise ResourceNotFoundError()
            async with self.db.workflow_transaction() as repo:
                career = CareerRecords(repo)
                await career.scope(context.user_id)
                candidate = await career.profile(request.candidate_id)
            if candidate is None or (
                request.automated and not candidate.scheduled_discovery
            ):
                raise ResourceNotFoundError()
        opts = self.settings.workflow
        connector = GreenhouseBoard(
            opts.job_request_timeout_seconds, opts.job_max_response_bytes
        )
        try:
            batch = await connector.retrieve(
                board, min(100, context.budget.max_sources)
            )
        except (TimeoutError, OSError, HTTPError, SourceUnavailable):
            return TaskResult(
                research=ResearchReport(
                    status="unavailable",
                    objective=request.objective,
                    subject_id=request.subject_id,
                    source_sync=SourceSync(
                        source_id=request.subject_id, status="unavailable"
                    ),
                    limitations=("source_unavailable",),
                    requests_consumed=1,
                )
            )
        return TaskResult(
            research=ResearchReport(
                status="partial" if batch.omitted else "complete",
                objective=request.objective,
                subject_id=request.subject_id,
                source_sync=SourceSync(
                    source_id=request.subject_id,
                    status="partial" if batch.omitted else "complete",
                    observed=batch.observed,
                    retained=len(batch.listings),
                    omitted=batch.omitted,
                ),
                requests_consumed=1,
            ),
            source_listings=batch.listings,
        )

    def allows_research(self, payload: ResearchInput) -> bool:
        return (
            self.research.allowed(payload)
            or self.hiring.allowed(payload)
            or self.recruitment.allowed(payload)
            or self.contacts.allowed(payload)
            or self.supervisor.allowed(payload)
            or self.career.allowed(payload)
            or (
                payload.objective == "discover_jobs"
                and self.settings.features.job_discovery
                and self.settings.features.candidate_intelligence
                and payload.candidate_id is not None
                and payload.subject_id in self.source_boards()
            )
            or (
                payload.objective == "source_sync"
                and payload.subject_id in self.source_boards()
            )
            or (
                self.settings.features.agent_diagnostic
                and payload.objective == "agent_diagnostic"
                and payload.subject_id == FIXTURE
            )
        )

    async def _submit(
        self,
        repo: WorkflowRecords,
        owner: UUID,
        payload: DiagnosticInput | AnalysisInput | ResearchInput,
        key: str,
        parent: WorkflowRun | None = None,
        *,
        priority: int = 0,
        scheduled_at: datetime | None = None,
    ) -> tuple[WorkflowRun, AuditEvent | None]:
        if isinstance(payload, ResearchInput):
            if not self.allows_research(payload):
                raise WorkflowConflict()
            definition = (
                AGENT_DIAGNOSTIC
                if payload.objective == "agent_diagnostic"
                else AGENT_RESEARCH
                if payload.objective == "agent_research"
                else CAREER_RESEARCH
                if self.career.allowed(payload)
                else RESEARCH
            )
        else:
            definition = (
                JOB_ANALYSIS if isinstance(payload, AnalysisInput) else DIAGNOSTIC
            )
        if definition == JOB_ANALYSIS and not self.settings.features.job_analysis:
            raise WorkflowConflict()
        self.registry.check(definition)
        existing = await repo.scoped_key(owner, definition.name, key)
        if existing:
            if (
                existing.priority != priority
                or existing.scheduled_at != scheduled_at
                or existing.input != payload
                or existing.definition != definition
                or existing.parent_id != (parent.id if parent else None)
            ):
                raise WorkflowConflict()
            return existing, None
        if (
            await repo.active_count(
                (
                    State.QUEUED,
                    State.RUNNING,
                    State.RETRY_PENDING,
                    State.CANCELLATION_REQUESTED,
                )
            )
            >= 128
        ):
            raise WorkflowConflict()
        now = self.clock()
        budget = self.settings.budgets.for_run()
        if parent is not None:
            budget = self.settings.budgets.for_run(parent.budget)
        if not -10 <= priority <= 10 or (
            scheduled_at is not None
            and (
                scheduled_at.utcoffset() is None
                or scheduled_at > now + timedelta(days=30)
            )
        ):
            raise WorkflowConflict()
        deadline = max(now, scheduled_at or now) + timedelta(
            seconds=min(
                budget.max_duration_seconds,
                self.settings.workflow.workflow_timeout_seconds,
            )
        )
        try:
            correlation_id = UUID(current_context().correlation_id or "")
        except ValueError:
            correlation_id = uuid4()
        run = WorkflowRun(
            owner_id=owner,
            correlation_id=correlation_id,
            definition=definition,
            input=payload,
            key=key,
            created_at=now,
            updated_at=now,
            deadline=deadline,
            priority=priority,
            scheduled_at=scheduled_at,
            budget=budget,
            max_attempts=len(definition.steps)
            * min(8, self.settings.workflow.task_max_attempts),
            tasks=tuple(TaskRun(step_id=step.id) for step in definition.steps),
            parent_id=parent.id if parent else None,
        )
        if not await repo.add(run, carrier_headers().get("traceparent")):
            raise WorkflowConflict()
        event = self._audit(
            run,
            AuditAction.WORKFLOW_SUBMITTED,
            AuditOutcome.ACCEPTED,
            {
                "definition": definition.name,
                "parent_id": str(parent.id) if parent else None,
            },
        )
        await repo.audit(event)
        await self._record(repo, run, "workflow.created", now)
        await self._record(repo, run, "workflow.queued", now)
        run = await self._advance(repo, run, now)
        await repo.save(run)
        return run, event

    async def submit(
        self,
        owner: UUID,
        payload: DiagnosticInput | AnalysisInput | ResearchInput,
        key: str,
        *,
        priority: int = 0,
        scheduled_at: datetime | None = None,
    ) -> WorkflowRun:
        with span(
            "workflow.submit",
            attributes={
                "workflow.name": (
                    JOB_ANALYSIS.name
                    if isinstance(payload, AnalysisInput)
                    else RESEARCH.name
                    if isinstance(payload, ResearchInput)
                    else DIAGNOSTIC.name
                ),
                "operation": "submit",
            },
            component="workflow",
        ):
            async with self.db.workflow_transaction() as repo:
                await repo.rows("select pg_advisory_xact_lock(17612450)")
                run, event = await self._submit(
                    repo,
                    owner,
                    payload,
                    key,
                    priority=priority,
                    scheduled_at=scheduled_at,
                )
        if event is not None:
            emit_audit(event)
            self.log.info(
                "workflow.submitted",
                workflow_id=str(run.id),
                workflow_name=run.definition.name,
                status=run.state.value,
            )
            self._observe_terminal(run)
        return run

    async def get_status(self, owner: UUID, run_id: UUID) -> WorkflowRun:
        async with self.db.workflow_transaction() as repo:
            return await self._owned(repo, owner, run_id)

    async def list_runs(self, owner: UUID) -> tuple[WorkflowRun, ...]:
        async with self.db.workflow_transaction() as repo:
            return await repo.list_owner(owner)

    async def get_history(self, owner: UUID, run_id: UUID) -> tuple[WorkflowEvent, ...]:
        async with self.db.workflow_transaction() as repo:
            await self._owned(repo, owner, run_id)
            return await repo.history(run_id)

    async def get_progress(self, owner: UUID, run_id: UUID) -> WorkflowProgress:
        run = await self.get_status(owner, run_id)
        complete = sum(task.state == TaskState.COMPLETED for task in run.tasks)
        failed = sum(task.state == TaskState.FAILED for task in run.tasks)
        skipped = sum(
            task.state in {TaskState.SKIPPED, TaskState.CANCELLED} for task in run.tasks
        )
        return WorkflowProgress(
            run_id=run.id,
            completed=complete,
            failed=failed,
            skipped=skipped,
            pending=sum(
                task.state in {TaskState.PENDING, TaskState.QUEUED}
                for task in run.tasks
            ),
            total=len(run.tasks),
            percent=(complete + failed + skipped) * 100 // len(run.tasks),
            active_steps=tuple(
                item.step_id for item in run.tasks if item.state == TaskState.RUNNING
            ),
            updated_at=run.updated_at,
            message=run.state.value.replace("_", " "),
        )

    async def cancel(self, owner: UUID, run_id: UUID) -> WorkflowRun:
        with span(
            "workflow.cancel",
            attributes={"workflow.name": DIAGNOSTIC.name, "operation": "cancel"},
            component="workflow",
        ):
            event: AuditEvent | None = None
            async with self.db.workflow_transaction() as repo:
                run = await self._owned(repo, owner, run_id, locked=True)
                if run.state in TERMINAL or run.state == State.CANCELLATION_REQUESTED:
                    return run
                now = self.clock()
                await self._record(repo, run, "workflow.cancel_requested", now)
                if any(task.state == TaskState.RUNNING for task in run.tasks):
                    run = transition(run, State.CANCELLATION_REQUESTED, now)
                    action = AuditAction.WORKFLOW_CANCEL_REQUESTED
                else:
                    run = await self._terminal(repo, run, State.CANCELLED, now)
                    action = AuditAction.WORKFLOW_CANCELLED
                event = self._audit(
                    run, action, AuditOutcome.ACCEPTED, {"state": run.state.value}
                )
                await repo.audit(event)
                await repo.save(run)
        if event is not None:
            emit_audit(event)
            self.log.info(
                "workflow.cancel",
                workflow_id=str(run.id),
                workflow_name=run.definition.name,
                status=run.state.value,
            )
            self._observe_terminal(run)
        return run

    async def retry(self, owner: UUID, run_id: UUID) -> WorkflowRun:
        with span(
            "workflow.retry",
            attributes={"workflow.name": DIAGNOSTIC.name, "operation": "retry"},
            component="workflow",
        ):
            async with self.db.workflow_transaction() as repo:
                await repo.rows("select pg_advisory_xact_lock(17612450)")
                parent = await self._owned(repo, owner, run_id, locked=True)
                if (
                    parent.state not in {State.FAILED, State.TIMED_OUT, State.PARTIAL}
                    or parent.parent_id is not None
                    or not any(
                        task.state == TaskState.FAILED
                        and task.error
                        and task.error.retryable
                        for task in parent.tasks
                    )
                    or any(
                        not self.registry.get(step.task).definition.idempotent
                        for step in parent.definition.steps
                    )
                ):
                    raise WorkflowConflict()
                run, submitted = await self._submit(
                    repo, owner, parent.input, f"replay-{run_id}", parent
                )
                replay = self._audit(
                    parent,
                    AuditAction.WORKFLOW_RETRIED,
                    AuditOutcome.ACCEPTED,
                    {"replay_id": str(run.id)},
                )
                await repo.audit(replay)
        if submitted is not None:
            emit_audit(submitted)
        emit_audit(replay)
        self.log.info(
            "workflow.retried",
            workflow_id=str(run.id),
            workflow_name=run.definition.name,
            status=run.state.value,
            parent_id=str(parent.id),
        )
        self._observe_terminal(run)
        return run

    async def _terminal(
        self,
        repo: WorkflowRecords,
        run: WorkflowRun,
        end: State,
        now: datetime,
        error: ErrorDetail | None = None,
    ) -> WorkflowRun:
        run = transition(run, end, now)
        tasks = tuple(
            task
            if task.state in _DONE
            else evolve(
                task,
                state=TaskState.CANCELLED
                if end == State.CANCELLED
                else TaskState.SKIPPED,
                lease_id=None,
                lease_until=None,
            )
            for task in run.tasks
        )
        await self._record(
            repo,
            run,
            f"workflow.{end.value}",
            now,
            reason=error.code.value if error else None,
        )
        terminal = evolve(run, tasks=tasks, error=error)
        return terminal

    async def _advance(
        self, repo: WorkflowRecords, run: WorkflowRun, now: datetime
    ) -> WorkflowRun:
        if run.state in TERMINAL:
            return run
        if run.state == State.CANCELLATION_REQUESTED:
            if not any(task.state == TaskState.RUNNING for task in run.tasks):
                return await self._terminal(repo, run, State.CANCELLED, now)
            return run
        if now >= run.deadline:
            return await self._terminal(
                repo, run, State.TIMED_OUT, now, ProviderTimeoutError().detail
            )
        snapshot = {item.step_id: item for item in run.tasks}
        capacity = self.settings.workflow.workflow_max_parallel_steps - sum(
            task.state in {TaskState.RUNNING, TaskState.QUEUED} for task in run.tasks
        )
        for step in run.definition.steps:
            task = snapshot[step.id]
            if task.state == TaskState.FAILED and not step.optional:
                return await self._terminal(repo, run, State.FAILED, now, task.error)
            if task.state != TaskState.PENDING or (
                task.available_at and task.available_at > now
            ):
                continue
            if any(snapshot[dep].state not in _DONE for dep in step.dependencies):
                continue
            if (
                step.when == "positive"
                and isinstance(run.input, DiagnosticInput)
                and run.input.sample == 0
            ):
                task = evolve(task, state=TaskState.SKIPPED)
                await self._record(repo, run, "task.skipped", now, task)
            elif capacity > 0:
                capacity -= 1
                task = await self._queue(repo, run, task, now)
            else:
                continue
            snapshot[step.id] = task
            run = _replace_task(run, task)
        if all(task.state in _DONE for task in run.tasks):
            incomplete = next(
                (task.error for task in run.tasks if task.state == TaskState.FAILED),
                None,
            )
            return await self._terminal(
                repo,
                run,
                State.PARTIAL
                if incomplete
                or any(
                    task.result
                    and (
                        (
                            task.result.analysis
                            and task.result.analysis.status != "complete"
                        )
                        or (
                            task.result.research
                            and task.result.research.status != "complete"
                        )
                    )
                    for task in run.tasks
                )
                else State.COMPLETED,
                now,
                incomplete,
            )
        if (
            run.state == State.RUNNING
            and not any(
                task.state in {TaskState.RUNNING, TaskState.QUEUED}
                for task in run.tasks
            )
            and any(
                task.state == TaskState.PENDING and task.available_at is not None
                for task in run.tasks
            )
        ):
            return transition(run, State.RETRY_PENDING, now)
        return run

    async def _queue(
        self,
        repo: WorkflowRecords,
        run: WorkflowRun,
        task: TaskRun,
        now: datetime,
    ) -> TaskRun:
        task = evolve(
            task,
            state=TaskState.QUEUED,
            ticket=uuid4(),
            available_at=now,
        )
        assert task.ticket is not None
        await repo.enqueue(
            TaskRequest(run_id=run.id, step_id=task.step_id, ticket=task.ticket),
            max(now, run.scheduled_at or now),
            run.priority,
        )
        await self._record(repo, run, "task.queued", now, task)
        return task

    async def claim(self, request: TaskRequest | None = None) -> Claim | None:
        async with self.db.workflow_transaction() as repo:
            await repo.rows("select pg_advisory_xact_lock(17612450)")
            now = self.clock()
            active = await repo.active_count(
                (State.RUNNING, State.CANCELLATION_REQUESTED)
            )
            selected = await repo.next_task(
                now,
                active < self.settings.workflow.workflow_max_concurrent_runs,
                request.ticket if request else None,
            )
            if selected is None or (
                request is not None
                and (request.run_id, request.step_id)
                != (selected.run_id, selected.step_id)
            ):
                return None
            request = selected
            await repo.retire_ticket(request.ticket)
            run = await repo.get(request.run_id, locked=True)
            if (
                run is None
                or run.state in TERMINAL
                or run.state == State.CANCELLATION_REQUESTED
                or now >= run.deadline
            ):
                return None
            task = next(
                (item for item in run.tasks if item.step_id == request.step_id), None
            )
            if (
                not task
                or task.state != TaskState.QUEUED
                or task.ticket != request.ticket
            ):
                return None
            step = next(
                step for step in run.definition.steps if step.id == task.step_id
            )
            policy = self.registry.get(step.task).definition
            if task.available_at is not None:
                get_metrics().task_queue_wait(
                    step.task,
                    max(0.0, (now - task.available_at).total_seconds()),
                )
            if run.state != State.RUNNING:
                run = transition(run, State.RUNNING, now)
                await self._record(repo, run, "workflow.started", now)
            try:
                if run.attempts >= run.max_attempts:
                    raise BudgetExceededError()
                reservation = policy.reservation
                if (
                    isinstance(run.input, AnalysisInput)
                    and self.settings.security.allow_external_providers
                ):
                    ref = self.job_pipeline.reference(run.input)
                    if ref.access == "public_api" or ref.platform == "official_careers":
                        reservation = ResearchUsage(
                            requests_consumed=self.settings.workflow.job_max_redirects
                            + 1,
                            sources_retrieved=1,
                        )
                if isinstance(run.input, ResearchInput):
                    if run.input.objective == "research_company" or (
                        run.input.objective == "company_intelligence"
                        and self.settings.features.company_research
                        and self.settings.security.allow_external_providers
                    ):
                        options = self.settings.research
                        requests = max(
                            1,
                            (
                                options.search_max_queries_per_run
                                if options.enabled
                                else 0
                            )
                            + (
                                options.web_max_redirects + 1
                                if options.web_extraction_enabled
                                else 0
                            ),
                        )
                        reservation = ResearchUsage(
                            requests_consumed=requests, sources_retrieved=1
                        )
                    elif (
                        run.input.objective
                        in {"recruitment_discover", "recruitment_intelligence"}
                        and self.recruitment.network_allowed()
                    ):
                        reservation = ResearchUsage(
                            requests_consumed=self.recruitment.request_allowance(),
                            sources_retrieved=self.settings.research.contact_discovery_max_sources,
                        )
                    elif (
                        run.input.objective == "technical_validation"
                        and self.contacts.allowance()
                        and run.budget.max_requests >= 4
                    ):
                        reservation = ResearchUsage(
                            requests_consumed=self.contacts.allowance()
                        )
                    elif (
                        run.input.objective == "agent_diagnostic"
                        and local_model_enabled(self.settings.ai)
                    ):
                        reservation = ResearchUsage(
                            requests_consumed=1, input_tokens=896, output_tokens=128
                        )
                    elif (
                        run.input.objective == "agent_research"
                        and step.task == "plan_research"
                        and run.budget.max_tokens >= 1024
                        and local_model_enabled(self.settings.ai)
                    ):
                        reservation = ResearchUsage(
                            requests_consumed=1, input_tokens=896, output_tokens=128
                        )
                    elif run.input.objective in {"source_sync", "discover_jobs"}:
                        reservation = ResearchUsage(
                            requests_consumed=1,
                            sources_retrieved=min(100, run.budget.max_sources),
                        )
                    elif run.input.objective in {
                        "process_document",
                        "index_document",
                        "resume_review",
                    }:
                        network = 2
                        if (
                            run.input.objective == "index_document"
                            and self.settings.research.embedding_provider == "ollama"
                        ):
                            network += 7
                        reservation = ResearchUsage(
                            requests_consumed=network, sources_retrieved=1
                        )
                usage = reserve(run.usage, reservation, run.budget)
            except BudgetExceededError as error:
                get_metrics().budget_exhaustion(run.definition.name)
                await self._record(repo, run, "execution.budget_exhausted", now, task)
                await repo.failure(
                    run,
                    task.step_id,
                    task.attempts,
                    error.detail.code.value,
                    now,
                    False,
                )
                outcome = (
                    State.PARTIAL
                    if any(item.result for item in run.tasks)
                    else State.FAILED
                )
                terminal = await self._terminal(repo, run, outcome, now, error.detail)
                await repo.save(terminal)
                self._metric_terminal(terminal)
                return None
            duration = min(
                policy.timeout_seconds,
                self.settings.workflow.task_timeout_seconds,
                (run.deadline - now).total_seconds(),
                180,
            )
            task = evolve(
                task,
                state=TaskState.RUNNING,
                lease_id=uuid4(),
                lease_until=now
                + timedelta(seconds=self.settings.workflow.worker_lease_seconds),
                attempts=task.attempts + 1,
            )
            run = evolve(
                _replace_task(run, task),
                attempts=run.attempts + 1,
                usage=usage,
                updated_at=now,
            )
            await repo.save(run)
            await self._record(repo, run, "task.started", now, task)
            return Claim(run, task, step, duration, request)

    async def _failed(
        self,
        repo: WorkflowRecords,
        run: WorkflowRun,
        task: TaskRun,
        error: ErrorDetail,
        now: datetime,
        *,
        timed_out: bool = False,
    ) -> WorkflowRun:
        step = next(step for step in run.definition.steps if step.id == task.step_id)
        policy = self.registry.get(step.task).definition
        eligible = policy.idempotent and error.retryable
        max_attempts = min(
            policy.retry.attempts, self.settings.workflow.task_max_attempts
        )
        if timed_out:
            get_metrics().task_timeout(step.task)
            await self._record(repo, run, "task.timed_out", now, task, error.code.value)
        if eligible and task.attempts < max_attempts and now < run.deadline:
            get_metrics().task_retry(step.task)
            delay = min(
                policy.retry.max_delay_seconds,
                self.settings.workflow.task_retry_max_delay_seconds,
                max(
                    policy.retry.initial_delay_seconds,
                    self.settings.workflow.task_retry_base_delay_seconds,
                )
                * 2 ** max(0, task.attempts - 1),
            )
            task = evolve(
                task,
                state=TaskState.PENDING,
                ticket=None,
                lease_id=None,
                lease_until=None,
                available_at=now + timedelta(seconds=uniform(delay / 2, delay)),
                error=error,
                dispatches=0,
            )
            await self._record(
                repo, run, "task.retry_scheduled", now, task, error.code.value
            )
        else:
            task = evolve(
                task,
                state=TaskState.FAILED,
                error=error,
                lease_id=None,
                lease_until=None,
            )
            await self._record(repo, run, "task.failed", now, task, error.code.value)
            await repo.failure(
                run, task.step_id, task.attempts, error.code.value, now, eligible
            )
        return _replace_task(run, task)

    async def finish(
        self,
        claim: Claim,
        result: TaskResult | None,
        error: ErrorDetail | None,
        *,
        timed_out: bool = False,
    ) -> bool:
        async with self.db.workflow_transaction() as repo:
            run = await repo.get(claim.run.id, locked=True)
            now = self.clock()
            if run is None or run.state in TERMINAL:
                return False
            task = next(
                item for item in run.tasks if item.step_id == claim.task.step_id
            )
            if (
                task.state != TaskState.RUNNING
                or task.lease_id != claim.task.lease_id
                or not task.lease_until
                or task.lease_until <= now
            ):
                return False
            if now >= run.deadline and run.state != State.CANCELLATION_REQUESTED:
                final = await self._advance(repo, run, now)
                await repo.save(final)
                self._metric_terminal(final)
                return False
            if run.state == State.CANCELLATION_REQUESTED:
                task = evolve(
                    task, state=TaskState.CANCELLED, lease_id=None, lease_until=None
                )
                get_metrics().task_cancelled(claim.step.task)
                await self._record(repo, run, "task.cancelled", now, task)
                run = _replace_task(run, task)
            elif error:
                run = await self._failed(
                    repo, run, task, error, now, timed_out=timed_out
                )
            elif result is not None:
                if (artifact := result.career_artifact) and result.research:
                    career = CareerRecords(repo)
                    await career.scope(run.owner_id)
                    candidate = await career.profile(artifact.profile_id, lock=True)
                    if (
                        candidate
                        and sha256(candidate.model_dump_json().encode()).hexdigest()
                        == result.career_profile_digest
                    ):
                        await career.store(run.owner_id, run.id, artifact)
                        private_result = evolve(
                            result.research, career_artifact_id=run.id
                        )
                    else:
                        private_result = evolve(
                            result.research,
                            status="partial",
                            limitations=("candidate_profile_changed",),
                        )
                    result = evolve(
                        result,
                        career_artifact=None,
                        career_profile_digest=None,
                        research=private_result,
                    )
                if result.source_listings or (
                    result.research
                    and result.research.objective == "discover_jobs"
                    and result.research.status != "unavailable"
                ):
                    snapshot = result.research
                    board = (
                        self.source_boards().get(snapshot.subject_id)
                        if snapshot
                        else None
                    )
                    if board is None:
                        raise WorkflowError()
                    source = HttpUrl(board_endpoint(board))
                    async with AsyncSession(bind=repo.connection) as session:
                        for job in sorted(
                            result.source_listings, key=lambda item: item.id
                        ):
                            listing = EvidenceRecord(
                                claim=EvidenceClaim(
                                    category=ClaimCategory.JOB,
                                    statement="Posting supplied title.",
                                    subject_id=job.id,
                                    job_id=job.id,
                                ),
                                source=EvidenceSource(
                                    url=source,
                                    source_type=SourceType.JOB_POSTING,
                                    policy=SourcePolicy(
                                        permission=SourcePermission.PERMITTED,
                                        basis="Configured Greenhouse public board",
                                    ),
                                    retrieved_at=job.first_observed_at,
                                ),
                                locator=f"greenhouse:jobs:{job.external_id}:title",
                                excerpt=job.raw_title or job.title,
                                observed_at=job.first_observed_at,
                                status=EvidenceStatus.SUPPORTED,
                            )
                            await save_observation(
                                session, job, (listing,), listing_only=True
                            )
                    if (
                        snapshot
                        and isinstance(run.input, ResearchInput)
                        and run.input.objective == "discover_jobs"
                        and run.input.candidate_id
                    ):
                        career = CareerRecords(repo)
                        await career.scope(run.owner_id)
                        candidate = await career.profile(
                            run.input.candidate_id, lock=True
                        )
                        if candidate and (
                            not run.input.automated or candidate.scheduled_discovery
                        ):
                            prefs = candidate.profile.preferences
                            matching = [
                                job
                                for job in result.source_listings
                                if prefs and discover(job, prefs, now)
                            ]
                            opportunities = (
                                rank_opportunities(matching, candidate.profile)
                                if self.settings.features.profile_matching
                                else tuple(job.id for job in matching)
                            )
                            if (
                                self.settings.features.in_app_monitoring
                                and candidate.in_app_notifications
                            ):
                                for identifier in opportunities:
                                    await career.notify(
                                        run.owner_id,
                                        candidate.profile.id,
                                        identifier,
                                        now,
                                    )
                            await career.store(
                                run.owner_id,
                                run.id,
                                CareerArtifact(
                                    profile_id=candidate.profile.id,
                                    kind="discovery",
                                    result=DiscoveryResult(opportunities=opportunities),
                                ),
                            )
                            snapshot = evolve(snapshot, career_artifact_id=run.id)
                        else:
                            snapshot = evolve(
                                snapshot,
                                status="partial",
                                limitations=("discovery_consent_changed",),
                            )
                    result = evolve(result, source_listings=(), research=snapshot)
                if result.analysis is not None:
                    async with AsyncSession(bind=repo.connection) as session:
                        report = await persist_report(session, result.analysis)
                    result = evolve(result, analysis=report)
                if result.index_batch and result.research:
                    batch = result.index_batch
                    await replace_chunks(
                        repo,
                        run.owner_id,
                        result.research.subject_id,
                        batch.model,
                        batch.chunks,
                        batch.vectors,
                        run.budget.max_tokens,
                    )
                    result = evolve(result, index_batch=None)
                if (
                    result.research
                    and result.research.objective in RECRUITMENT_OBJECTIVES
                ):
                    async with AsyncSession(bind=repo.connection) as session:
                        records, routes, verification = (
                            Evidence(session),
                            Routes(session),
                            Verification(session),
                        )
                        for item in result.publications:
                            await records.append(item.evidence)
                            await routes.save(item.route)
                        if result.research.objective in {
                            "contact_ownership",
                            "recruitment_discover",
                            "recruitment_intelligence",
                        }:
                            for outcome in result.research.contact_ownership:
                                await verification.append(outcome.assessment)
                    if result.research.graph:
                        await save_graph(
                            repo, run.owner_id, run.id, result.research.graph
                        )
                    result = evolve(result, publications=())
                if (
                    result.research
                    and (check := result.research.technical_validation)
                    and not check.cached
                ):
                    base = result.research.contact_ownership[0].assessment
                    async with AsyncSession(bind=repo.connection) as session:
                        await Verification(session).append(
                            evolve(
                                base,
                                observed_at=check.assessed_at,
                                mail_routing=check.routing,
                                mail_syntax_valid=check.syntax_valid,
                                deliverability=check.deliverability,
                            )
                        )
                if result.research and result.research.evidence:
                    async with AsyncSession(bind=repo.connection) as session:
                        for record in result.research.evidence:
                            await Evidence(session).append(record)
                task = evolve(
                    task,
                    state=TaskState.COMPLETED,
                    result=result,
                    error=None,
                    lease_id=None,
                    lease_until=None,
                )
                duration = max(
                    0, int((now - claim.run.updated_at).total_seconds() * 1000)
                )
                await self._record(
                    repo, run, "task.completed", now, task, duration_ms=duration
                )
                run = _replace_task(run, task)
            else:
                raise WorkflowError()
            final = await self._advance(repo, evolve(run, updated_at=now), now)
            await repo.save(final)
        self._observe_terminal(final)
        return True

    async def execute(self, request: TaskRequest) -> None:
        claim = await self.claim(request)
        if claim is None:
            return
        await self.execute_claim(claim)

    async def renew(self, claim: Claim) -> bool:
        async with self.db.workflow_transaction() as repo:
            run = await repo.get(claim.run.id, locked=True)
            now = self.clock()
            if run is None or run.state != State.RUNNING or now >= run.deadline:
                return False
            task = next(
                item for item in run.tasks if item.step_id == claim.task.step_id
            )
            if (
                task.state != TaskState.RUNNING
                or task.lease_id != claim.task.lease_id
                or task.lease_until is None
                or task.lease_until <= now
            ):
                return False
            task = evolve(
                task,
                lease_until=now
                + timedelta(seconds=self.settings.workflow.worker_lease_seconds),
            )
            await repo.save(_replace_task(run, task))
            return True

    async def execute_claim(self, claim: Claim) -> None:
        request = claim.request

        started = perf_counter()
        status = "failure"
        with traced_context(
            {"traceparent": request.traceparent} if request.traceparent else {}
        ):
            try:
                status = await self._execute_handler(claim)
            finally:
                get_metrics().task_execution(
                    claim.step.task, status, perf_counter() - started
                )

    async def _execute_handler(self, claim: Claim) -> str:
        request = claim.request
        registered = self.registry.get(claim.step.task)
        by_step = {item.step_id: item.result for item in claim.run.tasks}
        dependencies = tuple(
            result
            for dep in claim.step.dependencies
            if (result := by_step[dep]) is not None
        )
        context = ExecutionContext(
            request_id=request.ticket,
            run_id=claim.run.id,
            correlation_id=claim.run.correlation_id,
            user_id=claim.run.owner_id,
            started_at=self.clock(),
            budget=claim.run.budget,
        )
        with (
            context_scope(
                workflow_id=str(claim.run.id),
                correlation_id=str(claim.run.correlation_id),
                task_id=str(request.ticket),
                attempt_number=claim.task.attempts,
            ),
            span(
                "workflow.task.execute",
                attributes={
                    "workflow.name": claim.run.definition.name,
                    "task.name": claim.step.task,
                    "attempt": claim.task.attempts,
                },
                component="workflow",
            ),
        ):
            try:
                async with timeout(claim.timeout_seconds):
                    payload = claim.run.input
                    if isinstance(registered, RegisteredAnalysisTask) and isinstance(
                        payload, AnalysisInput
                    ):
                        execution = ensure_future(
                            registered.handler(payload, dependencies, context)
                        )
                    elif isinstance(registered, RegisteredResearchTask) and isinstance(
                        payload, ResearchInput
                    ):
                        execution = ensure_future(
                            registered.handler(payload, dependencies, context)
                        )
                    elif isinstance(registered, RegisteredTask) and isinstance(
                        payload, DiagnosticInput
                    ):
                        execution = ensure_future(
                            registered.handler(payload, dependencies, context)
                        )
                    else:
                        raise WorkflowError()
                    try:
                        interval = min(
                            self.settings.workflow.worker_heartbeat_seconds,
                            self.settings.workflow.worker_poll_interval_seconds,
                        )
                        while not (await wait({execution}, timeout=interval))[0]:
                            if not await self.renew(claim):
                                accepted = await self.finish(
                                    claim, None, ProviderTimeoutError().detail
                                )
                                return "cancelled" if accepted else "skipped"
                        value = TaskResult.model_validate(execution.result())
                    finally:
                        if not execution.done():
                            execution.cancel()
                            await gather(execution, return_exceptions=True)
            except TimeoutError:
                self.log.warning(
                    "task.timed_out",
                    task_name=claim.step.task,
                    status="timeout",
                )
                await self.finish(
                    claim, None, ProviderTimeoutError().detail, timed_out=True
                )
                return "timeout"
            except RepositoryError:
                raise
            except HiringIntelligenceError as error:
                await self.finish(claim, None, error.detail)
                return "failure"
            except Exception:
                await self.finish(claim, None, WorkflowError().detail)
                return "failure"
            else:
                return "success" if await self.finish(claim, value, None) else "skipped"

    async def _schedule_discovery(self, repo: WorkflowRecords, now: datetime) -> None:
        interval = self.settings.workflow.career_discovery_interval_minutes
        boards = tuple(self.source_boards())[:3]
        if not (
            interval
            and boards
            and self.settings.features.job_discovery
            and self.settings.features.candidate_intelligence
        ):
            return
        career = CareerRecords(repo)
        await career.scope(LOCAL_OWNER)
        slot = int(now.timestamp()) // (interval * 60)
        for profile in await career.scheduled():
            for board in boards:
                key = f"auto-{slot}-{profile.hex}-{board.hex}"
                if await repo.scoped_key(LOCAL_OWNER, RESEARCH.name, key):
                    continue
                request = ResearchInput(
                    objective="discover_jobs",
                    subject_id=board,
                    candidate_id=profile,
                    automated=True,
                )
                try:
                    await self._submit(repo, LOCAL_OWNER, request, key)
                except WorkflowConflict:
                    return

    async def maintain(self) -> None:
        async with self.db.workflow_transaction() as repo:
            if not await repo.lock_scheduler():
                return
            now = self.clock()
            await repo.heartbeat(now)
            if not await repo.maintenance_due(
                now,
                now
                + timedelta(
                    seconds=self.settings.workflow.worker_poll_interval_seconds
                ),
            ):
                return
            await self._schedule_discovery(repo, now)
            await repo.rows(
                "update hiring.workflow_queue q set status='retired' "
                "from hiring.workflow_runs r where r.id=q.run_id and q.status='queued' "
                "and r.state in "
                "('completed','partial','failed','cancelled','timed_out')"
            )
            get_metrics().workflow_active(
                DIAGNOSTIC.name, await repo.global_active_count()
            )
            diagnostics = await repo.diagnostics(now)
            get_metrics().queue_depth(int(diagnostics["queue_depth"]))
            get_metrics().failed_tasks(int(diagnostics["failed_tasks"]))
            terminal_runs: list[WorkflowRun] = []
            for run in await repo.active():
                original = run
                for task in run.tasks:
                    if (
                        task.state == TaskState.RUNNING
                        and task.lease_until
                        and task.lease_until <= now
                    ):
                        get_metrics().execution_recovery()
                        await self._record(
                            repo, run, "execution.recovery_started", now, task
                        )
                        if run.state == State.CANCELLATION_REQUESTED:
                            run = _replace_task(
                                run,
                                evolve(
                                    task,
                                    state=TaskState.CANCELLED,
                                    lease_id=None,
                                    lease_until=None,
                                ),
                            )
                        else:
                            run = await self._failed(
                                repo,
                                run,
                                task,
                                ProviderTimeoutError().detail,
                                now,
                                timed_out=True,
                            )
                        await self._record(repo, run, "execution.recovered", now, task)
                run = await self._advance(repo, run, now)
                if run.state in TERMINAL and original.state not in TERMINAL:
                    terminal_runs.append(run)
                if run != original:
                    await repo.save(evolve(run, updated_at=now))
        for terminal in terminal_runs:
            self._observe_terminal(terminal)
