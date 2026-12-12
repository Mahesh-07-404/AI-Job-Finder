from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from pydantic import HttpUrl

from sdk.company.resolver import EmployerObservation, resolve_company
from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)


def test_same_name_is_ambiguous() -> None:
    candidates = (
        CompanyIdentity(official_name="Example"),
        CompanyIdentity(official_name="Example"),
    )
    result = resolve_company("Example", None, existing=candidates)
    assert result.state == "ambiguous" and result.employer is None


def test_official_source_can_confirm_exact_vacancy() -> None:
    now = datetime.now(UTC)
    url = "https://jobs.lever.co/example/abc"
    evidence = EvidenceRecord(
        claim=EvidenceClaim(
            category=ClaimCategory.COMPANY_IDENTITY,
            statement=f"Example hires for {url}",
            subject_id=uuid5(NAMESPACE_URL, "company:example.org:example"),
        ),
        source=EvidenceSource(
            url=HttpUrl("https://example.org/careers"),
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=now,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        observed_at=now,
        status=EvidenceStatus.SUPPORTED,
        locator="careers:posting-link",
    )
    item = EmployerObservation(
        company_name="Example",
        website="https://example.org/",
        careers_url="https://example.org/careers",
        linked_job_url=url,
        evidence=evidence,
    )
    result = resolve_company("Example", url, observations=(item,))
    assert result.employer and result.employer.domains[0].hostname == "example.org"
    assert result.employer.careers_url and result.employer.evidence == (
        evidence.reference(),
    )
    assert (
        resolve_company(
            "Example", url, observations=(item.model_copy(update={"role": "agency"}),)
        ).employer
        is None
    )
    assert resolve_company("Example", url + "2", observations=(item,)).employer is None
