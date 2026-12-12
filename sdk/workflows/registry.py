"""Explicit task registration with validated data and no dynamic imports."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sdk.core import ExecutionContext, ResearchUsage
from sdk.core.errors import WorkflowError
from sdk.jobs.report import AnalysisInput
from sdk.research.models import ResearchInput
from sdk.workflows.models import (
    DiagnosticInput,
    TaskDefinition,
    TaskResult,
    WorkflowDefinition,
    WorkflowStep,
)

type Handler = Callable[
    [DiagnosticInput, tuple[TaskResult, ...], ExecutionContext], Awaitable[TaskResult]
]


@dataclass(frozen=True, slots=True)
class RegisteredTask:
    definition: TaskDefinition
    handler: Handler


@dataclass(frozen=True, slots=True)
class RegisteredAnalysisTask:
    definition: TaskDefinition
    handler: Callable[
        [AnalysisInput, tuple[TaskResult, ...], ExecutionContext], Awaitable[TaskResult]
    ]


@dataclass(frozen=True, slots=True)
class RegisteredResearchTask:
    definition: TaskDefinition
    handler: Callable[
        [ResearchInput, tuple[TaskResult, ...], ExecutionContext], Awaitable[TaskResult]
    ]


type Registered = RegisteredTask | RegisteredAnalysisTask | RegisteredResearchTask


class Registry:
    def __init__(self, tasks: tuple[Registered, ...]) -> None:
        self._tasks = {task.definition.name: task for task in tasks}
        if len(self._tasks) != len(tasks):
            raise ValueError("Duplicate task registration.")

    def with_tasks(self, *tasks: Registered) -> "Registry":
        return Registry((*self._tasks.values(), *tasks))

    def get(self, name: str) -> Registered:
        task = self._tasks.get(name)
        if task is None:
            raise WorkflowError()
        return task

    def check(self, definition: WorkflowDefinition) -> None:
        for step in definition.steps:
            self.get(step.task)


async def validate(
    data: DiagnosticInput, deps: tuple[TaskResult, ...], ctx: ExecutionContext
) -> TaskResult:
    return TaskResult(value=data.sample)


async def double(
    data: DiagnosticInput, deps: tuple[TaskResult, ...], ctx: ExecutionContext
) -> TaskResult:
    return TaskResult(value=deps[0].value * 2)


async def increment(
    data: DiagnosticInput, deps: tuple[TaskResult, ...], ctx: ExecutionContext
) -> TaskResult:
    return TaskResult(value=deps[0].value + 1)


async def summarize(
    data: DiagnosticInput, deps: tuple[TaskResult, ...], ctx: ExecutionContext
) -> TaskResult:
    return TaskResult(value=sum(item.value for item in deps))


DIAGNOSTIC = WorkflowDefinition(
    name="diagnostic",
    steps=(
        WorkflowStep(id="validate", task="validate"),
        WorkflowStep(id="double", task="double", dependencies=("validate",)),
        WorkflowStep(
            id="increment",
            task="increment",
            dependencies=("validate",),
            optional=True,
            when="positive",
        ),
        WorkflowStep(
            id="summary", task="summary", dependencies=("double", "increment")
        ),
    ),
)
JOB_ANALYSIS = WorkflowDefinition(
    name="job_analysis", steps=(WorkflowStep(id="analyze", task="analyze_job"),)
)

RESEARCH = WorkflowDefinition(
    name="bounded_research", steps=(WorkflowStep(id="research", task="run_research"),)
)

AGENT_DIAGNOSTIC = WorkflowDefinition(
    name="synthetic_agent",
    steps=(
        WorkflowStep(id="read", task="diagnose_fixture"),
        WorkflowStep(id="finish", task="diagnose_fixture", dependencies=("read",)),
    ),
)

CAREER_RESEARCH = WorkflowDefinition(
    name="career_research",
    steps=(WorkflowStep(id="career", task="career_research"),),
)

AGENT_RESEARCH = WorkflowDefinition(
    name="agent_research",
    steps=(
        WorkflowStep(id="plan", task="plan_research"),
        WorkflowStep(id="collect", task="collect_findings", dependencies=("plan",)),
        WorkflowStep(id="review", task="review_findings", dependencies=("collect",)),
        WorkflowStep(id="report", task="report_findings", dependencies=("review",)),
    ),
)

REGISTRY = Registry(
    tuple(
        RegisteredTask(
            TaskDefinition(
                name=name,
                idempotent=True,
                reservation=ResearchUsage(
                    requests_consumed=1,
                ),
            ),
            handler,
        )
        for name, handler in (
            ("validate", validate),
            ("double", double),
            ("increment", increment),
            ("summary", summarize),
        )
    )
)
