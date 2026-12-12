"""Keep unit tests isolated from the operator's dotenv and process settings."""

import os
from pathlib import Path

import pytest

from apps.config import _environment_fields


@pytest.fixture(autouse=True)
def isolate_configuration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    known = _environment_fields().keys() | {"APP_VERSION"}
    for key in tuple(os.environ):
        if key.upper() in known:
            monkeypatch.delenv(key)
