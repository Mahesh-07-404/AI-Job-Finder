from importlib import import_module
from pathlib import Path

import pytest
from typer.testing import CliRunner

from apps.cli.main import app
from apps.config import ConfigurationError, load_settings

RUNNER = CliRunner()


def test_loads_dotenv_with_process_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("APP_PORT=9000\n", encoding="utf-8")
    monkeypatch.delenv("APP_PORT", raising=False)
    assert load_settings().app_port == 9000
    monkeypatch.setenv("APP_PORT", "9001")
    assert load_settings().app_port == 9001


def test_invalid_config_does_not_expose_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_PORT", "sensitive-invalid-value")
    with pytest.raises(ConfigurationError) as error:
        load_settings()
    assert "sensitive-invalid-value" not in str(error.value)
    result = RUNNER.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "sensitive-invalid-value" not in result.output


def test_cli_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:example-test-value@localhost/db")
    assert RUNNER.invoke(app, ["--help"]).exit_code == 0
    assert RUNNER.invoke(app, ["version"]).stdout.strip() == "hiring-intelligence 0.1.0"
    result = RUNNER.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "Required: configuration OK" in result.output
    assert "Optional: Supabase PostgreSQL configured" in result.output
    assert "example-test-value" not in result.output


@pytest.mark.parametrize(
    "mode", ["", "?sslmode=prefer", "?sslmode=require&sslmode=disable"]
)
def test_remote_database_requires_tls(
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL", f"postgresql://test:fixture@db.example.invalid/postgres{mode}"
    )
    with pytest.raises(ConfigurationError):
        load_settings()


def test_tls_database_and_supabase_keys_are_hidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql://test:fixture@db.example.invalid/postgres?sslmode=verify-full",
    )
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "fixture-supabase-secret")
    settings = load_settings()
    assert "fixture-supabase-secret" not in repr(settings)
    result = RUNNER.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "fixture" not in result.output


@pytest.mark.parametrize("name", ["apps.api.main", "apps.cli.main", "sdk"])
def test_package_imports(name: str) -> None:
    assert import_module(name).__name__ == name
