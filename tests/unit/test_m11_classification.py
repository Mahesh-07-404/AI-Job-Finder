from datetime import UTC, datetime

from sdk.core.models.jobs import JobPosting
from sdk.jobs.classification import classify


def test_soc_grade_is_not_management() -> None:
    job = JobPosting(title="SOC Analyst L1", first_observed_at=datetime.now(UTC))
    result = classify(job)
    assert result.department == "cybersecurity"
    assert result.role_family == "soc_analysis"
    assert result.source_grade == "L1"
    assert result.management_responsibility is None
    assert result.evidence[0].matched_text == "SOC Analyst"


def test_ambiguity_and_explicit_department() -> None:
    job = JobPosting(
        title="Backend and cloud security engineer", first_observed_at=datetime.now(UTC)
    )
    result = classify(job)
    assert result.department == "unknown"
    assert (
        "backend" in result.specializations
        and "cloud_security" in result.specializations
    )
    result = classify(job.model_copy(update={"department": "Engineering"}))
    assert result.method == "explicit_department"
    assert result.department == "engineering"
