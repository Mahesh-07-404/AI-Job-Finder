"""Fictional published-address cases for the conservative discovery policy."""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import HttpUrl

from providers.research.public_contacts import published_contacts
from sdk.contacts.providers import ContactRequest
from sdk.core.enums import SourcePermission, SourceType
from sdk.core.models.evidence import EvidenceSource, SourcePolicy

FIXTURE = (
    Path(__file__).resolve().parents[2] / "evaluations/fixtures/m2125_publications.json"
)
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[item["id"] for item in CASES])
def test_published_mailbox_cases(case: dict[str, str | list[str]]) -> None:
    url = HttpUrl("https://example.org/careers")
    request = ContactRequest(company_id=uuid4(), official_host="example.org", url=url)
    source = EvidenceSource(
        url=url,
        source_type=SourceType.OFFICIAL_SITE,
        retrieved_at=datetime.now(UTC),
        policy=SourcePolicy(permission=SourcePermission.PERMITTED, basis="fixture"),
    )
    content = case["html"]
    assert isinstance(content, str)
    assert [
        item.address for item in published_contacts(request, content, source)
    ] == case["addresses"]
