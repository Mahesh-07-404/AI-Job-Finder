import pytest
from pydantic import HttpUrl

from sdk.core.models.jobs import JobInput
from sdk.jobs.resolver import InvalidJobURL, resolve, validate_url


@pytest.mark.parametrize(
    ("url", "platform", "job"),
    [
        (
            "https://job-boards.greenhouse.io/acme/jobs/123?gh_src=tracking",
            "greenhouse",
            "123",
        ),
        ("https://jobs.eu.lever.co/acme/123-abc/apply", "lever", "123-abc"),
        ("https://jobs.ashbyhq.com/acme/123-abc", "ashby", "123-abc"),
        ("https://www.linkedin.com/jobs/view/test-job-123", "linkedin", "123"),
        ("https://in.indeed.com/viewjob?jk=a12&utm_source=test", "indeed", "a12"),
        ("https://linkedin.com.example.org/jobs/view/123", "generic", None),
    ],
)
def test_source_references(url: str, platform: str, job: str | None) -> None:
    result = resolve(JobInput(url=HttpUrl(url)))
    assert result.platform == platform and result.external_job_id == job
    assert (
        result.canonical_url
        and validate_url(result.canonical_url) == result.canonical_url
    )
    if platform in {"linkedin", "indeed"}:
        assert result.access == "user_content_required"


@pytest.mark.parametrize(
    "value",
    [
        "file:///etc/hosts",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://10.1.2.3/",
        "https://169.254.169.254/",
        "https://localhost/",
        "https://service.internal/",
        "https://user:password@example.org/",
        "https://example.org:8080/",
        "https://example.org/\\foo",
        "https://example.org/%xx",
    ],
)
def test_rejects_unsafe_url(value: str) -> None:
    with pytest.raises(InvalidJobURL):
        validate_url(value)
