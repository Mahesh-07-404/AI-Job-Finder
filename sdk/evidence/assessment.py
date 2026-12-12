"""Claim-scoped assessment with policy, freshness, contradiction and deduplication."""

from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceClaim, EvidenceRecord, EvidenceReference
from sdk.core.validation import UtcTimestamp
from sdk.jobs.resolver import validate_url

MAX_AGES = {
    ClaimCategory.JOB: 30,
    ClaimCategory.FRESHNESS: 7,
    ClaimCategory.DOMAIN_OWNERSHIP: 90,
    ClaimCategory.COMPANY_IDENTITY: 180,
    ClaimCategory.RECRUITMENT_ROUTE: 30,
}
FIRST_PARTY = frozenset({SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING})
DEFERRED = frozenset(
    {ClaimCategory.CONTACT_OWNERSHIP, ClaimCategory.HIRING_RESPONSIBILITY}
)


class Citation(DomainModel):
    reference: EvidenceReference
    locator: str
    observed_at: UtcTimestamp
    source_kind: SourceType


class ClaimAssessment(DomainModel):
    claim: EvidenceClaim
    state: Literal[
        "supported",
        "partially_supported",
        "unsupported",
        "conflicting",
        "stale",
        "unknown",
    ]
    assessed_at: UtcTimestamp
    citations: tuple[Citation, ...] = ()
    contradictions: tuple[EvidenceReference, ...] = ()
    independent_sources: int = 0
    duplicates: int = 0
    reasons: tuple[str, ...] = ()


def assess(
    claim: EvidenceClaim, records: tuple[EvidenceRecord, ...], now: datetime
) -> ClaimAssessment:
    if now.utcoffset() is None:
        raise ValueError("Assessment time must be timezone-aware.")
    if claim.category in DEFERRED:
        return ClaimAssessment(
            claim=claim,
            state="unsupported",
            assessed_at=now,
            reasons=("This claim type requires a later evidence policy.",),
        )
    fresh: list[EvidenceRecord] = []
    stale = False
    observed = False
    conflicts: dict[EvidenceReference, None] = {}
    eligible: set[EvidenceReference] = set()
    opposition: list[tuple[EvidenceReference, tuple[EvidenceReference, ...]]] = []
    citations: list[Citation] = []
    urls: set[str] = set()
    hashes: set[str] = set()
    hosts: set[str] = set()
    duplicates = 0
    limit = timedelta(days=MAX_AGES.get(claim.category, 30))
    scoped = {record.reference(): record for record in records if record.claim == claim}
    for ref, record in sorted(
        scoped.items(),
        key=lambda item: (item[1].observed_at, str(item[0].record_id)),
        reverse=True,
    ):
        source = record.source
        if (
            source.policy.permission != SourcePermission.PERMITTED
            or not source.url
            or source.source_type == SourceType.USER_PROVIDED
            or not record.locator
            or record.observed_at > now
            or source.retrieved_at > now
            or source.published_at is not None
            and source.published_at > now
        ):
            continue
        if (
            source.policy.retention_until is not None
            and source.policy.retention_until < now
        ):
            continue
        try:
            url = validate_url(str(source.url))
        except ValueError:
            continue
        observed = True
        freshness = source.retrieved_at
        if claim.category == ClaimCategory.FRESHNESS and source.published_at:
            freshness = min(freshness, source.published_at)
        if now - freshness > limit or record.status == EvidenceStatus.STALE:
            stale |= record.status in {EvidenceStatus.STALE, EvidenceStatus.SUPPORTED}
            continue
        eligible.add(ref)
        if record.status == EvidenceStatus.CONFLICTING:
            opposition.append((ref, record.contradictions))
            continue
        if record.status != EvidenceStatus.SUPPORTED:
            continue
        digest = source.content_hash
        if url in urls or (digest and digest in hashes):
            duplicates += 1
            continue
        urls.add(url)
        if digest:
            hashes.add(digest)
        host = urlsplit(url).hostname or ""
        if host:
            hosts.add(host.removeprefix("www."))
        fresh.append(record)
        citations.append(
            Citation(
                reference=ref,
                locator=record.locator,
                observed_at=record.observed_at,
                source_kind=source.source_type,
            )
        )
    for ref, references in opposition:
        relevant = tuple(item for item in references if item in eligible)
        if relevant:
            conflicts[ref] = None
            conflicts.update(dict.fromkeys(relevant))
    strong_sources = (
        frozenset({SourceType.OFFICIAL_SITE})
        if claim.category
        in {
            ClaimCategory.COMPANY_IDENTITY,
            ClaimCategory.DOMAIN_OWNERSHIP,
            ClaimCategory.RECRUITMENT_ROUTE,
        }
        else FIRST_PARTY
    )
    # Mirrored observations and URLs from one site cannot promote a claim.
    state: Literal[
        "supported",
        "partially_supported",
        "unsupported",
        "conflicting",
        "stale",
        "unknown",
    ]
    if conflicts:
        state = "conflicting"
    elif any(record.source.source_type in strong_sources for record in fresh):
        state = "supported"
    elif fresh:
        state = "partially_supported"
    elif stale:
        state = "stale"
    else:
        state = "unsupported" if observed else "unknown"
    return ClaimAssessment(
        claim=claim,
        state=state,
        assessed_at=now,
        citations=tuple(citations),
        contradictions=tuple(conflicts),
        duplicates=duplicates,
        independent_sources=len(hosts),
        reasons=()
        if state == "supported"
        else ("No unopposed, fresh first-party evidence establishes the claim.",),
    )
