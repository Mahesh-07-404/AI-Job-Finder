import asyncio
from datetime import UTC, datetime

import pytest
from pydantic import HttpUrl

from providers.jobs.public_ats import SourceUnavailable
from providers.research.web_content import ApprovedWebContent
from sdk.core.enums import SourcePermission
from sdk.core.interfaces import ContentRequest
from sdk.core.models.evidence import SourcePolicy
from sdk.research.content import extract_html


def test_content_sections_keep_provenance_and_ignore_scripts() -> None:
    page = (
        "<title>Example</title><nav>hidden</nav><h1>Careers</h1>"
        "<p>Our work</p><script>execute</script><a href='/jobs'>Jobs</a>"
        "<a href='https://other.org/jobs'>Other</a>"
    )
    result = extract_html(
        page,
        "https://example.org/careers",
        datetime.now(UTC),
        SourcePolicy(permission=SourcePermission.PERMITTED, basis="fixture"),
    )
    assert result.source.content_hash
    assert result.sections[0].heading == "Careers"
    assert result.sections[0].locator == "html:section:1"
    assert (
        "execute" not in result.sections[0].text
        and "hidden" not in result.sections[0].text
    )
    assert tuple(map(str, result.links)) == ("https://example.org/jobs",)


def test_content_requires_permission() -> None:
    with pytest.raises(ValueError, match="permission"):
        extract_html(
            "<p>x</p>", "https://example.org/", datetime.now(UTC), SourcePolicy()
        )


def test_metadata_conflict_and_malformed_html() -> None:
    result = extract_html(
        '<title>Careers</title><meta property="og:title" content="Company Home">'
        "<h1>Openings</h1><p>Text",
        "https://example.org/careers",
        datetime.now(UTC),
        SourcePolicy(permission=SourcePermission.PERMITTED, basis="test"),
    )
    assert result.metadata["og:title"] == "Company Home"
    assert result.sections[0].text == "Text"
    assert "differ" in result.limitations[0]


def test_restricted_source_stays_blocked_when_listed() -> None:
    web = ApprovedWebContent(
        ("www.linkedin.com",), max_bytes=1000, redirects=0, timeout=1, concurrency=1
    )
    request = ContentRequest(
        url=HttpUrl("https://www.linkedin.com/jobs/view/123"),
        policy=SourcePolicy(permission=SourcePermission.PERMITTED, basis="test"),
    )
    with pytest.raises(SourceUnavailable):
        asyncio.run(web.retrieve(request))
