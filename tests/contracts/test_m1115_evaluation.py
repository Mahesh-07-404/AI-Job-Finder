"""Synthetic evaluation cases for the versioned role taxonomy."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sdk.core.models.jobs import JobPosting
from sdk.jobs.classification import classify

FILE = Path(__file__).resolve().parents[2] / "evaluations/fixtures/m1115_research.json"
ROWS = json.loads(FILE.read_text(encoding="utf-8"))["classification"]


@pytest.mark.parametrize("case", ROWS, ids=[item["title"] for item in ROWS])
def test_classification_evaluation(case: dict[str, str]) -> None:
    job = JobPosting(title=case["title"], first_observed_at=datetime.now(UTC))
    result = classify(job)
    assert result.department == case["department"]
    if "seniority" in case:
        assert result.seniority == case["seniority"]
    if "specialization" in case:
        assert case["specialization"] in result.specializations
    assert result.management_responsibility is None
