import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from pydantic import HttpUrl

from providers.research.public_contacts import published_contacts
from sdk.contacts.providers import (
    ContactGateway,
    ContactRequest,
    ContactResponse,
    PublishedContact,
)
from sdk.core.context import ExecutionContext
from sdk.core.enums import SourcePermission, SourceType
from sdk.core.models.evidence import EvidenceSource, SourcePolicy
from sdk.core.models.research import ResearchBudget


def test_only_labeled_first_party_role_mailboxes_are_emitted() -> None:
    url = HttpUrl("https://example.org/careers")
    request = ContactRequest(company_id=uuid4(), official_host="example.org", url=url)
    source = EvidenceSource(
        url=url,
        source_type=SourceType.OFFICIAL_SITE,
        retrieved_at=datetime.now(UTC),
        policy=SourcePolicy(permission=SourcePermission.PERMITTED),
    )
    body = """
    <a href="mailto:jobs@example.org">Email job applications</a>
    <a href="mailto:careers@example.org">Contact us</a>
    <a href="mailto:someone@example.org">Recruitment contact</a>
    <a href="mailto:jobs@example.net">Job applications</a>
    <a href="mailto:careers@example.org?bcc=other@example.org">Recruitment</a>
    <p>Email job applications: hiring@example.org</p>
    <p>Do not email applications: careers@example.org</p>
    <script><a href="mailto:recruitment@example.org">Recruitment</a></script>
    """
    findings = published_contacts(request, body, source)
    assert [entry.address for entry in findings] == [
        "jobs@example.org",
        "hiring@example.org",
    ]
    assert findings[1].method == "labeled_text"
    assert findings[0].locator == "html:mailto:1"


def test_gateway_rejects_wrong_organization_and_unapproved_hosts() -> None:
    async def run() -> None:
        now = datetime.now(UTC)
        url = HttpUrl("https://example.org/careers")
        request = ContactRequest(
            company_id=uuid4(), official_host="example.org", url=url
        )
        source = EvidenceSource(
            url=url,
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=now,
            content_hash="a" * 64,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED, basis="fixture"),
        )
        counts: list[int] = []

        class Provider:
            async def collect(
                self, _request: ContactRequest, _context: ExecutionContext
            ) -> ContactResponse:
                counts.append(1)
                return ContactResponse(
                    state="found",
                    request_allowance=1,
                    observations=(
                        PublishedContact(
                            address="jobs@example.org",
                            company_id=uuid4(),
                            purpose="applications",
                            source=source,
                            locator="html:mailto:1",
                        ),
                    ),
                )

        context = ExecutionContext(
            started_at=now,
            budget=ResearchBudget(
                max_requests=3,
                max_sources=2,
                max_tokens=100,
                max_duration_seconds=10,
            ),
        )
        assert (
            await ContactGateway(Provider(), (), 1).collect(request, context)
        ).state == "unsupported"
        assert counts == []
        result = await ContactGateway(Provider(), ("example.org",), 1).collect(
            request, context
        )
        assert result.state == "not_found" and not result.observations
        assert len(counts) == 1

    asyncio.run(run())
