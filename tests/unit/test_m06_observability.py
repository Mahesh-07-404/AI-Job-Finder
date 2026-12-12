"""M06 unit coverage for redaction, configuration, telemetry and diagnostics."""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from typer.testing import CliRunner

from apps.api.main import create_app
from apps.cli.main import app
from apps.config import Settings, load_settings
from apps.observability import build_config
from apps.worker.metrics_server import WorkerMetricsServer
from sdk.core.errors import ProviderTimeoutError
from sdk.observability.audit import (
    AuditAction,
    AuditOutcome,
    audit_event,
    audit_fields,
)
from sdk.observability.configuration import (
    ObservabilityConfig,
    configure_runtime,
    reset_runtime_config,
)
from sdk.observability.context import (
    ObservationContext,
    bind_context,
    context_scope,
    current_context,
    decode_task_context,
    encode_task_context,
    ensure_identifier,
    request_context,
    reset_context,
    validate_identifier,
)
from sdk.observability.errors import classify_exception
from sdk.observability.health import evaluate, probe
from sdk.observability.instrumentation.sqlalchemy import operation
from sdk.observability.logger import configure_logging, get_logger
from sdk.observability.metrics import (
    Metrics,
    reset_metrics,
)
from sdk.observability.models import HealthComponent, HealthState
from sdk.observability.redaction import (
    REDACTED,
    REDACTED_EMAIL,
    REDACTED_URL,
    redact,
    redact_headers,
    scrub_text,
)
from sdk.observability.tracing import (
    configure_tracing,
    current_trace_ids,
    span,
    tracing_state,
)
from sdk.observability.usage import AIUsageObservation, VerificationObservation

RUNNER = CliRunner()
NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def isolated_observability() -> Iterator[None]:
    reset_runtime_config()
    reset_metrics()
    yield
    reset_runtime_config()
    reset_metrics()


def test_redaction_removes_credentials_urls_and_contacts() -> None:
    text = (
        "password=supersecret token=abc123 "
        "Authorization: Bearer abcdefghijklmnop "
        "postgresql://user:secret@db.example.invalid:5432/app?sslmode=require "
        "https://example.invalid/path?token=abc "
        "eyJabcdefgh.eyJabcdefgh.eyJabcdefgh "
        "sk-abcdefghijklmnopqrst "
        "person@example.com"
    )
    cleaned = scrub_text(text)
    for value in (
        "supersecret",
        "abc123",
        "abcdefghijklmnop",
        "postgresql://",
        "token=abc",
        "eyJabcdefgh",
        "sk-abcdefghijklmnopqrst",
        "person@example.com",
    ):
        assert value not in cleaned
    assert REDACTED in cleaned
    assert REDACTED_EMAIL in cleaned
    assert REDACTED_URL in cleaned


def test_redaction_is_recursive_and_shape_preserving() -> None:
    payload = {
        "password": "one",
        "nested": {"api_key": "two", "list": ["person@example.com", 3]},
        "safe": "ok",
        "secret": SecretStr("three"),
    }
    cleaned = redact(payload)
    assert cleaned == {
        "password": REDACTED,
        "nested": {"api_key": REDACTED, "list": [REDACTED_EMAIL, 3]},
        "safe": "ok",
        "secret": REDACTED,
    }
    assert redact_headers({"Authorization": "Bearer abcdefghijk"}) == {
        "Authorization": REDACTED
    }


def test_context_validation_rejects_untrusted_identifiers() -> None:
    assert validate_identifier("a" * 32) == str(UUID("a" * 32))
    assert validate_identifier("bad id with spaces") is None
    assert validate_identifier("x" * 65) is None
    assert validate_identifier(123) is None
    generated, accepted = ensure_identifier("bad id")
    assert not accepted and len(generated) == 32

    context, request_ok, correlation_ok = request_context("bad id", None)
    assert context.request_id != "bad id"
    assert not request_ok and not correlation_ok

    context, request_ok, correlation_ok = request_context("a" * 16, "b" * 16)
    assert request_ok and correlation_ok
    assert context.request_id == "a" * 16

    token = bind_context(request_id="a" * 16)
    try:
        with context_scope(workflow_id=str(uuid4())):
            assert current_context().request_id == "a" * 16
            assert current_context().workflow_id is not None
    finally:
        reset_context(token)


def test_task_context_round_trip_is_allowlisted() -> None:
    context = ObservationContext(
        request_id="a" * 16,
        correlation_id="b" * 16,
        workflow_id=str(uuid4()),
        task_id=str(uuid4()),
        attempt_number=2,
    )
    decoded = decode_task_context(encode_task_context(context))
    assert decoded == context
    assert decode_task_context('{"unexpected":"value"}') is None
    assert decode_task_context("not-json") is None
    assert decode_task_context("x" * 2048) is None


def test_configuration_cannot_disable_redaction() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"observability": {"log_redaction_enabled": False}})
    with pytest.raises(ValueError):
        ObservabilityConfig(redaction_enabled=False)
    with pytest.raises(ValidationError):
        Settings.model_validate({"observability": {"metrics_path": "/health"}})
    with pytest.raises(ValidationError):
        Settings.model_validate({"observability": {"audit_retention_days": 0}})


def test_deployed_settings_require_json_and_a_metrics_token() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {"app_env": "production", "logging": {"format": "text"}}
        )
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {"app_env": "production", "logging": {"format": "json"}}
        )
    accepted = Settings.model_validate(
        {
            "app_env": "production",
            "logging": {"format": "json"},
            "observability": {"metrics_enabled": False},
        }
    )
    assert accepted.logging.format == "json"


def test_external_telemetry_requires_explicit_permission() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {
                "observability": {
                    "tracing_enabled": True,
                    "otel_exporter_otlp_endpoint": "https://telemetry.example.com",
                }
            }
        )
    permitted = Settings.model_validate(
        {
            "observability": {
                "tracing_enabled": True,
                "otel_exporter_otlp_endpoint": "https://telemetry.example.com",
                "otel_export_allowed": True,
            }
        }
    )
    assert permitted.observability.otel_export_allowed
    local = Settings.model_validate(
        {
            "observability": {
                "tracing_enabled": True,
                "otel_exporter_otlp_endpoint": "http://127.0.0.1:4318",
            }
        }
    )
    assert local.observability.otel_exporter_otlp_endpoint is not None


def test_example_environment_keeps_telemetry_local() -> None:
    settings = load_settings(
        env_file=Path(__file__).resolve().parents[2] / ".env.example",
        environ={},
    )
    assert settings.observability.log_redaction_enabled is True
    assert not settings.observability.tracing_enabled
    assert settings.observability.metrics_enabled


def test_metrics_endpoint_requires_the_configured_token() -> None:
    token = "fixture-metrics-token-000000"
    settings = Settings.model_validate({"observability": {"metrics_token": token}})
    app_ = create_app(settings)
    with TestClient(app_) as client:
        client.get("/health")
        assert client.get("/metrics").status_code == 401
        assert (
            client.get(
                "/metrics", headers={"Authorization": "Bearer wrong"}
            ).status_code
            == 401
        )
        response = client.get("/metrics", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert "http_requests_total" in response.text
        assert response.headers["cache-control"] == "no-store"


def test_metrics_endpoint_can_be_disabled() -> None:
    settings = Settings.model_validate({"observability": {"metrics_enabled": False}})
    app_ = create_app(settings)
    with TestClient(app_) as client:
        assert client.get("/metrics").status_code == 404


def test_readiness_is_not_ready_without_a_database() -> None:
    app_ = create_app(Settings())
    with TestClient(app_) as client:
        response = client.get("/ready")
        assert response.status_code == 503
        payload = response.json()
        assert payload["status"] == "not_ready"
        assert payload["database"] == "not_configured"
        assert any(
            item["name"] == "database" and item["state"] == "unavailable"
            for item in payload["components"]
        )


def test_request_correlation_headers_and_bounded_logging() -> None:
    app_ = create_app(Settings())
    with TestClient(app_) as client:
        response = client.get("/health", headers={"x-request-id": "a" * 16})
        assert response.headers["x-request-id"] == "a" * 16
        assert response.headers["x-request-id-accepted"] == "true"
        rejected = client.get("/health", headers={"x-request-id": "bad id"})
        assert rejected.headers["x-request-id-accepted"] == "false"
        assert rejected.headers["x-request-id"] != "bad id"
        assert rejected.headers["x-correlation-id"]


def test_error_classification_never_retains_messages() -> None:
    observation = classify_exception(ProviderTimeoutError(), component="provider")
    assert observation.category.value == "provider_unavailable"
    assert observation.retryable is True
    assert observation.message == "An external provider is unavailable."
    unexpected = classify_exception(ValueError("raw detail"), component="api")
    assert unexpected.category.value == "unexpected"
    assert unexpected.message == "An unexpected application error occurred."


def test_audit_contract_redacts_metadata_and_rejects_bad_actions() -> None:
    event = audit_event(
        action=AuditAction.WORKFLOW_SUBMITTED,
        outcome=AuditOutcome.ACCEPTED,
        actor_ref="local-operator",
        target_ref=str(uuid4()),
        correlation_id="c" * 16,
        occurred_at=NOW,
        metadata={"password": "not-a-real-secret", "state": "queued"},
    )
    assert event.metadata["password"] == REDACTED
    assert json.dumps(audit_fields(event)) == json.dumps(audit_fields(event))
    with pytest.raises(ValidationError):
        audit_event(
            action="INVALID",
            outcome=AuditOutcome.ACCEPTED,
            occurred_at=NOW,
        )


def test_health_evaluation_distinguishes_required_components() -> None:
    ready = evaluate(
        [
            HealthComponent(name="database", state=HealthState.OK, required=True),
            HealthComponent(name="worker", state=HealthState.DISABLED),
        ]
    )
    assert ready.status == "ok"
    degraded = evaluate(
        [
            HealthComponent(name="database", state=HealthState.OK, required=True),
            HealthComponent(name="worker", state=HealthState.DEGRADED),
        ]
    )
    assert degraded.status == "degraded"
    not_ready = evaluate(
        [HealthComponent(name="database", state=HealthState.UNAVAILABLE, required=True)]
    )
    assert not_ready.status == "not_ready"


def test_health_probe_times_out_without_raising() -> None:
    async def slow() -> HealthState:
        await asyncio.sleep(1)
        return HealthState.OK

    component = asyncio.run(probe("slow", slow, timeout_seconds=0.01))
    assert component.state == HealthState.UNAVAILABLE
    assert component.detail == "probe timed out"


def test_usage_contracts_require_pricing_references() -> None:
    with pytest.raises(ValidationError):
        AIUsageObservation(
            provider_name="fixture",
            model_id="fixture-model",
            success=True,
            estimated_cost=Decimal("0.01"),
            observed_at=NOW,
        )
    observation = AIUsageObservation(
        provider_name="fixture",
        model_id="fixture-model",
        success=True,
        estimated_cost=Decimal("0.01"),
        pricing_reference_version="2026-12",
        observed_at=NOW,
    )
    assert observation.usage_known is False
    verification = VerificationObservation(not_found_outcomes=1, observed_at=NOW)
    assert verification.not_found_outcomes == 1


def test_metric_labels_are_bounded() -> None:
    registry = Metrics(enabled=True)
    registry.http_request("TRACE", "bad route with spaces", 200, 0.01)
    registry.task_execution("Task With Spaces!", "weird", 0.5)
    rendered = registry.render().decode()
    assert 'route="unmatched"' in rendered
    assert 'method="OTHER"' in rendered
    assert 'task="other"' in rendered
    assert "bad route with spaces" not in rendered
    assert 'status="other"' in rendered


def test_tracing_disabled_is_inert_and_bounded() -> None:
    config = ObservabilityConfig(tracing_enabled=False)
    configure_tracing(config)
    assert tracing_state().status == "disabled"
    with span("demo", attributes={"http.route": "/health", "password": "secret"}):
        trace_id, span_id = current_trace_ids()
        assert trace_id is None and span_id is None


def test_sqlalchemy_operation_classification() -> None:
    assert operation("select payload from hiring.jobs") == "select"
    assert operation("-- comment\ninsert into t values (1)") == "insert"
    assert operation("with x as (select 1) select * from x") == "other"
    assert operation("  ") == "other"


def test_worker_metrics_server_enforces_the_token(tmp_path: Path) -> None:
    settings = Settings.model_validate(
        {
            "observability": {
                "metrics_token": "fixture-worker-token-0000",
                "metrics_multiprocess_dir": str(tmp_path),
            }
        }
    )
    config = build_config(settings, "worker")
    configure_runtime(config)
    server = WorkerMetricsServer(config, host="127.0.0.1", port=0)
    server.start()
    try:
        assert server._server is not None
        port = server._server.server_address[1]
        with pytest.raises(HTTPError):
            urlopen(f"http://127.0.0.1:{port}/metrics", timeout=2).close()
        request = Request(
            f"http://127.0.0.1:{port}/metrics",
            headers={"Authorization": "Bearer fixture-worker-token-0000"},
        )
        with urlopen(request, timeout=2) as response:
            assert response.status == 200
    finally:
        server.stop()


def test_cli_observability_doctor_and_demo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = RUNNER.invoke(app, ["observability", "doctor"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["status"] == "ok"

    fail = RUNNER.invoke(app, ["observability", "doctor"])
    assert fail.exit_code == 0

    checked = RUNNER.invoke(app, ["observability", "doctor", "--check"])
    assert checked.exit_code == 0
    assert json.loads(checked.stdout)["readiness"] is not None

    demo = RUNNER.invoke(app, ["observability", "demo", "--fail"])
    assert demo.exit_code == 0
    payload = json.loads(demo.stdout)
    assert payload["failure_emitted"] is True
    assert payload["redaction"]["sample"] == {"password": REDACTED}


def test_cli_invalid_metrics_path_fails_safely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("METRICS_PATH", "/health")
    result = RUNNER.invoke(app, ["observability", "doctor"])
    assert result.exit_code == 1
    assert "Invalid application configuration" in result.output


def test_logging_json_contract_contains_required_fields(
    tmp_path: Path,
) -> None:
    stream = (tmp_path / "log.txt").open("w", encoding="utf-8")
    settings = Settings.model_validate({"logging": {"format": "json"}})
    config = build_config(settings, "api")
    configure_logging(config, stream=stream)
    get_logger("api").info("test.event", password="not-a-real-secret", status="ok")
    stream.close()
    parsed = json.loads((tmp_path / "log.txt").read_text(encoding="utf-8").strip())
    assert parsed["event"] == "test.event"
    assert parsed["service"] == "hiring-intelligence"
    assert parsed["environment"] == "development"
    assert parsed["component"] == "api"
    assert parsed["password"] == REDACTED
    assert parsed["timestamp"].endswith("Z")


def test_tracing_reconfiguration_can_disable_an_existing_provider() -> None:
    config = ObservabilityConfig(
        enabled=True, tracing_enabled=True, otel_trace_sample_rate=1
    )
    configure_tracing(config, force=True)
    with span("test.first"):
        assert current_trace_ids()[0]
    configure_tracing(ObservabilityConfig())
    with span("test.disabled"):
        assert current_trace_ids() == (None, None)
    configure_tracing(config)
    with span("test.second"):
        assert current_trace_ids()[0]


def test_foreign_logging_and_tracebacks_do_not_emit_raw_payload(tmp_path: Path) -> None:
    import logging

    with (tmp_path / "secure.log").open("w", encoding="utf-8") as stream:
        configure_logging(ObservabilityConfig(log_format="json"), stream=stream)
        try:
            raise RuntimeError("fictional unstructured candidate text")
        except RuntimeError:
            logging.getLogger("fixture").exception(
                "untrusted full body: fictional private note"
            )
            get_logger("api").exception("test.fixed_event")
    output = (tmp_path / "secure.log").read_text(encoding="utf-8")
    assert "fictional" not in output
    assert "RuntimeError" in output
