"""Offline workflow invariants and HTTP operator gate."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from apps.api.main import create_app
from apps.config import load_settings
from sdk.core import ResearchUsage
from sdk.core.errors import BudgetExceededError, WorkflowError
from sdk.workflows.budgets import reserve
from sdk.workflows.models import State, WorkflowDefinition, WorkflowStep, transition
from sdk.workflows.registry import REGISTRY


def test_registry_and_graph_validation() -> None:
    with pytest.raises(ValidationError):
        WorkflowDefinition(
            name="cycle",
            steps=(
                WorkflowStep(id="a", task="double", dependencies=("b",)),
                WorkflowStep(id="b", task="increment", dependencies=("a",)),
            ),
        )
    with pytest.raises(ValidationError):
        WorkflowDefinition(
            name="missing",
            steps=(WorkflowStep(id="a", task="double", dependencies=("z",)),),
        )
    with pytest.raises(WorkflowError):
        REGISTRY.get("os.system")
    assert transition.__module__ == "sdk.workflows.models"
    assert State.COMPLETED.value == "completed"


def test_budget_reserves_attempts_without_allowing_overspend() -> None:
    settings = load_settings(environ={"RESEARCH_MAX_REQUESTS": "1"}, env_file=None)
    usage = reserve(
        ResearchUsage(), ResearchUsage(requests_consumed=1), settings.budgets.for_run()
    )
    with pytest.raises(BudgetExceededError):
        reserve(usage, ResearchUsage(requests_consumed=1), settings.budgets.for_run())


def test_operator_gate() -> None:
    settings = load_settings(
        env_file=None,
        environ={
            "WORKER_ENABLED": "true",
            "DATABASE_URL": "postgresql://localhost:54322/postgres",
            "WORKFLOW_ADMIN_TOKEN": "fixture-local-operator-token-000000",
        },
    )
    with TestClient(create_app(settings)) as client:
        assert (
            client.post("/v1/workflows/diagnostic", json={"sample": 7}).status_code
            == 401
        )
        assert client.post(f"/v1/workflows/{uuid4()}/cancel").status_code == 401
        assert client.post("/v1/workflows/arbitrary", json={}).status_code == 405


def test_template_is_disabled_by_default() -> None:
    example = Path(__file__).resolve().parents[2] / ".env.example"
    settings = load_settings(env_file=example, environ={})
    assert not settings.workflow.worker_enabled
    assert datetime.now(UTC).tzinfo is UTC
