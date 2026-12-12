from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import HttpUrl, ValidationError

from sdk.core import (
    ApplicationRecord,
    ApplicationStatus,
    ApplicationStatusChange,
    CandidateEducation,
    CandidateExperience,
    CandidateProfile,
    CandidateSkill,
    CompanyDomain,
    CompanyIdentity,
    CompanyRelationship,
    Department,
    DraftExport,
    DraftRequest,
    DraftRevision,
    DraftStatus,
    DraftType,
    ExecutionContext,
    JobInput,
    JobLocation,
    JobPosting,
    JobPreferences,
    JobReference,
    JobRequirements,
    OutreachDraft,
    ResearchBudget,
    ResearchProgress,
    ResearchRequest,
    ResearchRun,
    ResearchUsage,
    SalaryRange,
)
from sdk.core.enums import (
    CompanyRelationshipType,
    ResearchStage,
    ResearchState,
    ResolutionStatus,
)
from sdk.core.errors import ProviderTimeoutError

NOW = datetime(2026, 12, 10, 7, tzinfo=UTC)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"description": " "},
        {"company_name": "Example Labs"},
        {"url": "ftp://example.com/foo"},
        {"url": "https://person:secret@example.com"},
        {"description": "Role", "unknown_field": True},
        {"schema_version": "9.0", "description": "Role"},
    ],
)
def test_job_input_rejects_malformed_inputs(data: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        JobInput.model_validate(data)


def test_job_and_company_preserve_unknowns_and_round_trip() -> None:
    job = JobPosting(title="Engineer", first_observed_at=NOW)
    assert job.salary is None and job.company_id is None and job.status == "unknown"
    assert job.requirements.minimum_experience_months is None
    assert JobPosting.model_validate_json(job.model_dump_json()) == job
    assert job.id != JobPosting(title="Engineer", first_observed_at=NOW).id
    assert JobReference(job_id=job.id).external_id is None

    company = CompanyIdentity(
        alternative_names=("Example Labs",),
        status=ResolutionStatus.POSSIBLE,
        departments=(Department(name="Engineering"),),
        domains=(CompanyDomain(hostname="EXAMPLE.COM"),),
        relationships=(
            CompanyRelationship(
                related_company_id=uuid4(),
                relationship=CompanyRelationshipType.RECRUITMENT_AGENCY,
            ),
        ),
    )
    assert (
        company.official_name is None and company.domains[0].hostname == "example.com"
    )
    assert CompanyIdentity.model_validate_json(company.model_dump_json()) == company


def test_company_confirmation_requires_evidence() -> None:
    with pytest.raises(ValidationError, match="official name and evidence"):
        CompanyIdentity(official_name="Example Labs", status=ResolutionStatus.CONFIRMED)
    with pytest.raises(ValidationError, match="Confirmed domains require evidence"):
        CompanyDomain(hostname="example.com", status=ResolutionStatus.CONFIRMED)


def test_timestamp_normalization_and_uuid_validation() -> None:
    data = {"title": "Engineer", "first_observed_at": "2026-12-10T12:30:00+05:30"}
    job = JobPosting.model_validate(data)
    assert job.first_observed_at == NOW
    assert job.first_observed_at.tzinfo is UTC
    with pytest.raises(ValidationError):
        JobPosting.model_validate(data | {"first_observed_at": "2026-12-10T12:30:00"})
    with pytest.raises(ValidationError):
        JobPosting.model_validate(data | {"id": "invalid"})
    with pytest.raises(ValidationError):
        job.title = "Other"


def test_requirement_and_salary_ranges() -> None:
    with pytest.raises(ValidationError):
        JobRequirements(minimum_experience_months=24, maximum_experience_months=12)
    with pytest.raises(ValidationError):
        SalaryRange(currency="USD", minimum=Decimal("101"), maximum=Decimal("100"))
    with pytest.raises(ValidationError):
        SalaryRange(currency="usd", minimum=Decimal("101"))
    salary = SalaryRange(currency="USD", minimum=Decimal("100.10"))
    assert salary.model_dump(mode="json")["minimum"] == "100.10"


@pytest.mark.parametrize(
    "changes",
    [
        {"max_requests": 0},
        {"max_tokens": True},
        {"max_duration_seconds": -2},
        {"max_sources": "4"},
        {"max_estimated_cost": "0.25"},
        {"max_estimated_cost": "-0.1", "currency": "USD"},
    ],
)
def test_budget_bounds(changes: dict[str, object]) -> None:
    data = {
        "max_requests": 2,
        "max_sources": 2,
        "max_tokens": 64,
        "max_duration_seconds": 5,
    }
    with pytest.raises(ValidationError):
        ResearchBudget.model_validate(data | changes)


def test_research_run_and_context_preserve_partial_usage() -> None:
    budget = ResearchBudget(
        max_requests=2, max_sources=2, max_tokens=64, max_duration_seconds=5
    )
    request = ResearchRequest(job_input=JobInput(description="Role"), budget=budget)
    usage = ResearchUsage(
        input_tokens=0, estimated_cost=Decimal("0.003"), currency="USD"
    )
    assert usage.output_tokens is None and usage.input_tokens == 0
    progress = ResearchProgress(
        stage=ResearchStage.REPORTING, percent_complete=90, usage=usage
    )
    run = ResearchRun(
        request=request,
        state=ResearchState.PARTIAL,
        progress=progress,
        created_at=NOW,
        started_at=NOW,
        finished_at=NOW,
    )
    context = ExecutionContext(run_id=run.id, started_at=NOW, budget=budget)
    assert ExecutionContext.model_validate_json(context.model_dump_json()) == context
    with pytest.raises(ValidationError):
        ResearchRun(request=request, created_at=NOW, state=ResearchState.FAILED)
    failed = ResearchRun(
        request=request,
        created_at=NOW,
        finished_at=NOW,
        state=ResearchState.FAILED,
        error=ProviderTimeoutError().detail,
    )
    assert failed.error and failed.error.retryable


def test_candidate_profile_and_drafts_round_trip_without_delivery() -> None:
    profile = CandidateProfile(
        skills=(CandidateSkill(name="Python"),),
        experience=(CandidateExperience(title="Developer"),),
        education=(CandidateEducation(qualification="Certificate"),),
        preferences=JobPreferences(locations=(JobLocation(city="Chennai"),)),
    )
    job_id = uuid4()
    request = DraftRequest(
        draft_type=DraftType.FOLLOW_UP,
        job_id=job_id,
        candidate_profile_id=profile.id,
    )
    draft = OutreachDraft(
        draft_type=request.draft_type,
        job_id=job_id,
        status=DraftStatus.EXPORTED,
        body="Following up on my application.",
        created_at=NOW,
        updated_at=NOW,
    )
    revision = DraftRevision(
        draft_id=draft.id, revision=2, body=draft.body, revised_at=NOW
    )
    export = DraftExport(
        draft_id=draft.id,
        revision=revision.revision,
        format="text",
        content=revision.body,
        exported_at=NOW,
    )
    assert DraftExport.model_validate_json(export.model_dump_json()) == export
    assert OutreachDraft.model_validate_json(draft.model_dump_json()) == draft
    assert draft.recipient is None
    for extras in ({"status": "sent"}, {"send_at": NOW}, {"revision": 0}):
        with pytest.raises(ValidationError):
            OutreachDraft.model_validate(draft.model_dump() | extras)
    with pytest.raises(ValidationError):
        OutreachDraft(
            draft_type=DraftType.FOLLOW_UP,
            recipient="careers@example.com",
            body="Message",
            created_at=NOW,
            updated_at=NOW,
        )

    application = ApplicationRecord(
        job_id=job_id, user_id=uuid4(), created_at=NOW, updated_at=NOW
    )
    assert application.status == ApplicationStatus.SAVED
    change = ApplicationStatusChange(
        application_id=application.id,
        actor_user_id=application.user_id,
        previous_status=application.status,
        status=ApplicationStatus.APPLIED_MANUALLY,
        changed_at=NOW,
    )
    assert change.status != application.status
    with pytest.raises(ValidationError):
        ApplicationStatusChange.model_validate(
            change.model_dump() | {"actor_user_id": None}
        )


def test_job_url_and_official_domain_are_separate() -> None:
    job = JobInput(url=HttpUrl("https://example.com/jobs/abc"))
    company = CompanyIdentity(domains=(CompanyDomain(hostname="example.com"),))
    assert job.url and job.url.host == company.domains[0].hostname
    assert company.status == ResolutionStatus.UNKNOWN
