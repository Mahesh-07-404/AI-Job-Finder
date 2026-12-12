from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pydantic import HttpUrl

from sdk.company.intelligence import CompanyProfile
from sdk.contacts.ownership import ownership, publication
from sdk.contacts.providers import PublishedContact
from sdk.core.enums import EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.evidence import EvidenceSource, SourcePolicy


def test_ownership_freshness_and_no_deliverability_inference() -> None:
    now = datetime.now(UTC)
    company_id = uuid4()
    source = EvidenceSource(
        source_type=SourceType.OFFICIAL_SITE,
        url=HttpUrl("https://example.org/careers"),
        retrieved_at=now,
        content_hash="a" * 64,
        policy=SourcePolicy(
            permission=SourcePermission.PERMITTED, basis="first-party fixture"
        ),
    )
    item = publication(
        PublishedContact(
            address="jobs@example.org",
            company_id=company_id,
            purpose="applications",
            source=source,
            locator="html:mailto:1",
        )
    )
    company = CompanyProfile(
        company_id=company_id,
        observed_name="Fiction",
        official_domains=("example.org",),
        status="confirmed_scope",
        assessed_at=now,
    )
    outcome = ownership(item.route, company, (item.evidence,), now)
    assert outcome.state == "authoritative"
    assert outcome.assessment.deliverability.status == "not_checked"
    assert (
        ownership(item.route, company, (item.evidence,), now + timedelta(days=31)).state
        == "stale"
    )
    contrary = item.evidence.model_copy(
        update={
            "id": uuid4(),
            "status": EvidenceStatus.CONFLICTING,
            "contradictions": (item.evidence.reference(),),
        }
    )
    result = ownership(item.route, company, (item.evidence, contrary), now)
    assert result.state == "conflicting" and result.assessment.ownership.contradictions
