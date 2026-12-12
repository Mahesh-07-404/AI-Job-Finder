from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from typer.testing import CliRunner

from apps.api.main import create_app
from apps.cli.main import app
from apps.config import ConfigurationError, Settings, load_settings
from apps.config_diagnostics import redact
from sdk.core import ResearchBudget
from sdk.core.errors import BudgetExceededError

DSN = (
    "postgresql://fixture:p%40ss@Pooler.Example.invalid:5432/postgres"
    "?application_name=Example%20App&sslmode=require"
)


def test_source_precedence_and_testing_isolation(tmp_path: Path) -> None:
    source = tmp_path / "chosen.env"
    source.write_text(
        "APP_PORT=9000\nOPENAI_API_KEY=synthetic-file\n", encoding="utf-8"
    )
    assert load_settings(env_file=source, environ={}).app_port == 9000
    assert load_settings(env_file=source, environ={"APP_PORT": "9001"}).app_port == 9001
    assert (
        load_settings(
            env_file=source,
            environ={"APP_PORT": "9001"},
            overrides={"APP_PORT": 9002},
        ).app_port
        == 9002
    )
    test = load_settings(
        env_file=source,
        environ={"OPENAI_API_KEY": "synthetic-process"},
        profile="testing",
    )
    assert test.app_port == 8000 and not test.ai.openai_api_key.get_secret_value()


def test_database_normalizes_only_scheme_and_rejects_conflicts() -> None:
    settings = load_settings(environ={"DATABASE_URL": DSN}, env_file=None)
    assert settings.database_url.get_secret_value() == DSN.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1,
    )
    assert "p%40ss" not in repr(settings)
    with pytest.raises(ConfigurationError):
        load_settings(
            environ={"DATABASE_URL": DSN, "DB_SSL_MODE": "verify-full"}, env_file=None
        )
    with pytest.raises(ConfigurationError):
        load_settings(
            environ={"DATABASE_URL": DSN.replace(":5432", ":6543")}, env_file=None
        )
    assert (
        load_settings(
            environ={
                "DATABASE_URL": "postgresql://localhost:54322/postgres",
                "DB_CONNECTION_MODE": "local",
            },
            env_file=None,
        )
        .database_url.get_secret_value()
        .endswith(":54322/postgres")
    )


@pytest.mark.parametrize(
    "values",
    [
        {"APP_ENV": "invalid"},
        {"APP_ENV": ""},
        {"APP_VERSION": "9.0"},
        {"APP_ENV": "production", "APP_DEBUG": "true"},
        {"APP_HOST": "0.0.0.0"},
        {"SECURITY_ALLOWED_ORIGINS": '["*"]'},
        {"SECURITY_REDACT_SECRETS": "false"},
        {"DB_ECHO": "true"},
        {"WORKER_ENABLED": "true"},
        {"WORKER_HEARTBEAT_SECONDS": "60", "WORKER_LEASE_SECONDS": "100"},
        {"RESEARCH_MAX_COST_USD": "-0.01"},
        {"FEATURE_AI_DRAFTING": "true"},
        {
            "AI_ENABLED": "true",
            "AI_PROVIDER": "openai",
            "AI_MODEL": "fixture",
            "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
        },
        {"RESEARCH_ENABLED": "true", "SEARCH_PROVIDER": "tavily"},
        {
            "CONTACT_VERIFICATION_ENABLED": "true",
            "CONTACT_VERIFICATION_PROVIDER": "hunter",
        },
        {"STORAGE_ENABLED": "true"},
    ],
)
def test_invalid_profiles_and_capabilities(values: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        load_settings(environ=values, env_file=None)


def test_configured_feature_and_budget() -> None:
    settings = load_settings(
        environ={
            "AI_ENABLED": "true",
            "AI_PROVIDER": "openai",
            "AI_MODEL": "fixture",
            "OPENAI_API_KEY": "synthetic-test-key",
            "FEATURE_AI_DRAFTING": "true",
            "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
            "WORKER_ENABLED": "true",
            "DATABASE_URL": "postgresql://localhost:54322/postgres",
            "RESEARCH_MAX_COST_USD": "0",
        },
        env_file=None,
    )
    requested = ResearchBudget(
        max_requests=1, max_sources=1, max_tokens=10, max_duration_seconds=1
    )
    assert settings.budgets.for_run(requested).max_estimated_cost == Decimal(0)
    with pytest.raises(BudgetExceededError):
        settings.budgets.for_run(
            ResearchBudget(
                max_requests=100,
                max_sources=1,
                max_tokens=10,
                max_duration_seconds=1,
            )
        )


def test_safe_diagnostics_and_api_injection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DSN)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "synthetic-secret-fixture")
    runner = CliRunner()
    for command in ("validate", "show", "doctor"):
        output = runner.invoke(app, ["config", command])
        assert output.exit_code == 0
        assert (
            "p%40ss" not in output.output
            and "synthetic-secret-fixture" not in output.output
        )
    assert "not tested" in runner.invoke(app, ["config", "doctor"]).output
    monkeypatch.setenv("DATABASE_URL", "not-a-url-with-fixture-secret")
    invalid = runner.invoke(app, ["config", "show"])
    assert invalid.exit_code == 1 and "fixture-secret" not in invalid.output
    with TestClient(create_app(Settings(app_name="Injected"))) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/config").status_code == 404
    assert redact(
        {"nested": [{"Authorization": "fixture", "key": SecretStr("fixture")}]}
    ) == {
        "nested": [{"Authorization": "<redacted>", "key": "<redacted>"}],
    }


def test_example_loads_without_external_access() -> None:
    config = load_settings(
        env_file=Path(__file__).resolve().parents[2] / ".env.example", environ={}
    )
    assert config.app_env == "development" and not config.ai.enabled
    with pytest.raises(ConfigurationError):
        load_settings(
            overrides={"FEATURE_EMAIL_SENDING": True}, env_file=None, environ={}
        )
