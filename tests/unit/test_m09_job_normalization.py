from decimal import Decimal

from sdk.core.models.jobs import JobInput
from sdk.jobs.extraction import extract
from sdk.jobs.normalization import normalize
from sdk.jobs.resolver import resolve


def test_normalizes_only_supplied_fields() -> None:
    data = JobInput(
        description="""Title: Sr. Software Eng.
    Company: Synthetic Company
    Employment type: Full-time
    Workplace: Remote within India
    Salary: ₹4–7 LPA
    Experience: 0–2 years
    Skills: JS, Postgres, K8s
    """
    )
    ref = resolve(data)
    job = normalize(ref, extract(data, ref))
    assert job and job.title == "Senior Software Engineer" and job.raw_title
    assert job.workplace_type == "remote" and job.remote_eligibility
    assert job.status == "unknown"
    assert job.requirements.skills == ("JavaScript", "PostgreSQL", "Kubernetes")
    assert job.requirements.maximum_experience_months == 24
    assert job.salary and job.salary.minimum == Decimal(400000)
