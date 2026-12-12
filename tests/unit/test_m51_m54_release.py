from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from scripts.check_release_gates import RECORD, ReleaseDecision
from sdk.career import match, rank_opportunities
from sdk.core.models.jobs import JobPosting, JobRequirements
from sdk.core.models.profiles import CandidateProfile, CandidateSkill


def test_ranking_preserves_known_zero_and_stable_ties_before_unknown() -> None:
    candidate = CandidateProfile(skills=(CandidateSkill(name="python"),))
    now = datetime.now(UTC)

    def job(identifier: int, *required: str) -> JobPosting:
        return JobPosting(
            id=UUID(int=identifier),
            title="Fixture job",
            first_observed_at=now,
            requirements=JobRequirements(skills=required),
        )

    jobs = [job(1), job(4, "SQL"), job(3, "Python"), job(2, "Python", "python")]
    assert match(jobs[2], candidate).score == match(jobs[3], candidate).score == 100
    assert rank_opportunities(jobs, candidate) == tuple(
        UUID(int=index) for index in (2, 3, 4, 1)
    )


def test_release_manifest_rejects_inconsistent_production_approval() -> None:
    record = ReleaseDecision.model_validate_json(RECORD.read_text(encoding="utf-8"))
    data = record.model_dump()
    if record.decision == "ready":
        data["gates"][0]["status"] = "fixture_verified"
    else:
        data["decision"] = "ready"
    with pytest.raises(ValidationError):
        ReleaseDecision.model_validate(data)
