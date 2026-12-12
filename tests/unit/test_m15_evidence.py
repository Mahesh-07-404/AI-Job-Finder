from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pydantic import HttpUrl

from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.evidence.assessment import assess

NOW = datetime(2026, 12, 11, tzinfo=UTC)
CLAIM = EvidenceClaim(
    category=ClaimCategory.JOB,
    statement="Synthetic vacancy contains a title.",
    subject_id=uuid4(),
)


def record(host: str, age: int = 0) -> EvidenceRecord:
    at = NOW - timedelta(days=age)
    source = EvidenceSource(
        url=HttpUrl(f"https://{host}/careers"),
        source_type=SourceType.OFFICIAL_SITE,
        retrieved_at=at,
        policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        content_hash="a" * 64,
    )
    return EvidenceRecord(
        claim=CLAIM,
        source=source,
        locator="html:title",
        observed_at=at,
        status=EvidenceStatus.SUPPORTED,
    )


def test_fresh_duplicate_stale_and_no_evidence() -> None:
    outcome = assess(CLAIM, (record("example.org"), record("example.net")), NOW)
    assert outcome.state == "supported" and outcome.duplicates == 1
    assert len(outcome.citations) == outcome.independent_sources == 1
    assert assess(CLAIM, (record("example.org", 31),), NOW).state == "stale"
    assert assess(CLAIM, (), NOW).state == "unknown"


def test_contradictions_are_preserved() -> None:
    supporting = record("example.org")
    contrary = record("example.net").model_copy(
        update={
            "status": EvidenceStatus.CONFLICTING,
            "contradictions": (supporting.reference(),),
        }
    )
    outcome = assess(CLAIM, (supporting, contrary), NOW)
    assert outcome.state == "conflicting"
    assert set(outcome.contradictions) == {supporting.reference(), contrary.reference()}


def test_different_claim_and_user_provided_data_cannot_promote() -> None:
    observed = record("example.org")
    unrelated = observed.model_copy(
        update={"claim": CLAIM.model_copy(update={"statement": "Other assertion"})}
    )
    supplied = observed.model_copy(
        update={
            "source": EvidenceSource(
                source_type=SourceType.USER_PROVIDED,
                retrieved_at=NOW,
                policy=SourcePolicy(permission=SourcePermission.PERMITTED),
            ),
            "status": EvidenceStatus.UNKNOWN,
        }
    )
    assert assess(CLAIM, (unrelated, supplied), NOW).state == "unknown"
