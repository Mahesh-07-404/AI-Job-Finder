from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sdk.career import discover, draft, match, propose_skills
from sdk.core.enums import JobStatus, WorkplaceType
from sdk.core.models.jobs import JobPosting, JobRequirements
from sdk.core.models.profiles import CandidateProfile, CandidateSkill, JobPreferences


def test_discovery_filters_status_expiry_and_unknown_strict_preferences() -> None:
    now = datetime.now(UTC)
    job = JobPosting(
        title="Python Engineer", status=JobStatus.OPEN, first_observed_at=now
    )
    assert discover(job, JobPreferences(titles=("Python",)), now)
    assert not discover(job, JobPreferences(titles=("Py",)), now)
    assert not discover(
        job, JobPreferences(workplace_types=(WorkplaceType.REMOTE,)), now
    )
    expired = job.model_copy(update={"expires_at": now - timedelta(days=1)})
    assert not discover(expired, JobPreferences(), now)


def test_extraction_proposes_without_confirmation_or_personal_contact() -> None:
    result = propose_skills(
        (("page:1", "Skills: Python, SQL, private@example.com\nSkills: python"),)
    )
    assert [(item.skill, item.locator) for item in result.proposals] == [
        ("Python", "page:1"),
        ("SQL", "page:1"),
    ]


def test_match_and_draft_use_only_confirmed_shared_skills() -> None:
    now = datetime.now(UTC)
    job = JobPosting(
        title="Software Engineer",
        first_observed_at=now,
        requirements=JobRequirements(
            skills=("Python", "SQL"), minimum_experience_months=24
        ),
    )
    profile = CandidateProfile(skills=(CandidateSkill(name="Python"),))
    result = match(job, profile)
    assert result.score == 50 and result.skill_gaps == ("SQL",)
    assert result.eligibility == result.experience == "review_required"
    message = draft(job, profile, now, uuid4())
    assert message.supporting_candidate_facts == ("Python",)
    assert "SQL" not in message.body and "24" not in message.body
    assert message.recipient is None
