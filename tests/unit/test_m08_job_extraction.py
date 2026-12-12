from pydantic import HttpUrl

from providers.jobs.public_ats import parse
from sdk.core.models.jobs import JobInput
from sdk.jobs.extraction import extract
from sdk.jobs.resolver import resolve


def test_metadata_and_untrusted_scripts() -> None:
    data = JobInput(url=HttpUrl("https://example.com/jobs/12"))
    body = """<script>private script</script><script type="application/ld+json">
    {"@type":"JobPosting","title":"Engineer","hiringOrganization":{"name":"Example"},
    "description":"<p>Build tools</p>",
    "jobLocation":{"address":{"addressCountry":"IN"}}}
    </script>"""
    result = extract(data, resolve(data), body=body, page_url=str(data.url))
    assert result.fields["description"] == "Build tools"
    assert result.locators["company"] == "json_ld:company"
    assert result.outcome == "partial" and result.content_hash


def test_restricted_pasted_fallback() -> None:
    data = JobInput(
        url=HttpUrl("https://www.linkedin.com/jobs/view/123"),
        description="Job title: Engineer\nCompany: Example\nSkills:\nPython",
    )
    result = extract(data, resolve(data))
    assert result.fields["skills"] == "Python"
    assert result.origin == "user_provided"


def test_documented_greenhouse_shape() -> None:
    ref = resolve(
        JobInput(url=HttpUrl("https://job-boards.greenhouse.io/example/jobs/123"))
    )
    fields = parse(
        "greenhouse", {"id": 123, "title": "Intern", "content": "<p>Apply now</p>"}, ref
    )
    assert fields["description"] == "Apply now"


def test_documented_lever_shape() -> None:
    ref = resolve(JobInput(url=HttpUrl("https://jobs.lever.co/example/a1")))
    fields = parse(
        "lever",
        {
            "id": "a1",
            "text": "Analyst",
            "descriptionPlain": "Observe",
            "categories": {"commitment": "Full-time"},
        },
        ref,
    )
    assert fields["title"] == "Analyst" and fields["employment"] == "Full-time"


def test_documented_ashby_shape_filters_unlisted_postings() -> None:
    ref = resolve(JobInput(url=HttpUrl("https://jobs.ashbyhq.com/example/a1")))
    fields = parse(
        "ashby",
        {
            "jobs": [
                {"jobUrl": str(ref.canonical_url), "title": "Unlisted"},
                {
                    "jobUrl": str(ref.canonical_url),
                    "title": "Listed",
                    "isListed": True,
                    "location": "Chennai",
                    "secondaryLocations": [{"location": "Mumbai"}],
                },
            ]
        },
        ref,
    )
    assert fields["title"] == "Listed" and fields["location"] == ["Chennai", "Mumbai"]
