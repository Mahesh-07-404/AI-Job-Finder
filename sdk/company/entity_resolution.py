"""Conservative entity matching and reversible review decisions."""

import re
import unicodedata
from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from pydantic import Field

from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import EvidenceRecord, EvidenceReference
from sdk.core.models.jobs import JobPosting
from sdk.core.validation import UtcTimestamp
from sdk.jobs.resolver import validate_url

type Decision = Literal[
    "confirmed", "suggested", "conflicting", "unresolved", "rejected"
]


class EntityMatch(DomainModel):
    subject_id: UUID
    candidate_id: UUID
    kind: Literal["company", "job"]
    decision: Decision
    reasons: tuple[str, ...]
    evidence: tuple[EvidenceReference, ...] = ()
    policy_version: str = "1"


class MergeReview(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    match: EntityMatch
    action: Literal["confirm", "reject", "reverse"]
    reviewed_at: UtcTimestamp
    reason: str
    reverses: UUID | None = None


def normalize_name(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").casefold()
    words = re.findall(r"[^\W_]+", normalized)
    while words and words[-1] in {
        "inc",
        "ltd",
        "limited",
        "llc",
        "corp",
        "corporation",
        "pvt",
        "plc",
    }:
        words.pop()
    return " ".join(words)


def permitted_record(record: EvidenceRecord, now: datetime, *, age_days: int) -> bool:
    return (
        record.status == EvidenceStatus.SUPPORTED
        and record.source.policy.permission == SourcePermission.PERMITTED
        and record.source.source_type
        in {SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING}
        and record.source.url is not None
        and bool(record.locator)
        and now - timedelta(days=age_days)
        <= record.source.retrieved_at
        <= record.observed_at
        <= now
        and (record.source.published_at is None or record.source.published_at <= now)
        and (
            record.source.policy.retention_until is None
            or record.source.policy.retention_until > now
        )
    )


def _is_vacancy_identity_claim(
    record: EvidenceRecord, company: CompanyIdentity
) -> bool:
    name, separator, url = record.claim.statement.partition(" hires for ")
    if (
        not separator
        or not url
        or not name
        or record.reference() not in company.evidence
    ):
        return False
    return normalize_name(name) == normalize_name(company.official_name)


def companies(
    left: CompanyIdentity,
    right: CompanyIdentity,
    records: tuple[EvidenceRecord, ...],
    now: datetime,
) -> EntityMatch:
    if left.id == right.id:
        raise ValueError("A candidate must be a separate record.")
    matched_name = bool(
        {
            normalize_name(name)
            for name in (left.official_name, *left.alternative_names)
            if name
        }
        & {
            normalize_name(name)
            for name in (right.official_name, *right.alternative_names)
            if name
        }
        - {""}
    )
    domains = [
        {item.hostname for item in company.domains if item.status == "confirmed"}
        for company in (left, right)
    ]
    decision: Decision = "unresolved"
    reasons = ("No comparable identity evidence.",)
    refs: tuple[EvidenceReference, ...] = ()
    bindings: list[EvidenceReference] = []
    related = any(
        link.related_company_id == target.id
        for company, target in ((left, right), (right, left))
        for link in company.relationships
    )
    if related or (domains[0] and domains[1] and not (domains[0] & domains[1])):
        decision, reasons = (
            "conflicting",
            ("Separate organizations or contradictory confirmed domains.",),
        )
    elif matched_name or domains[0] & domains[1]:
        decision, reasons = "suggested", ("Name or domain overlap requires review.",)
        for common in sorted(domains[0] & domains[1]):
            bindings.clear()
            for company in (left, right):
                allowed = {
                    ref
                    for domain in company.domains
                    if domain.hostname == common
                    for ref in domain.evidence
                }
                for record in records:
                    if (
                        record.reference() in allowed
                        and record.claim.subject_id == company.id
                        and record.claim.category == ClaimCategory.DOMAIN_OWNERSHIP
                        and record.claim.statement
                        == f"Official employer domain: {common}"
                        and urlsplit(str(record.source.url)).hostname == common
                        and record.source.source_type == SourceType.OFFICIAL_SITE
                        and permitted_record(record, now, age_days=90)
                    ):
                        bindings.append(record.reference())
                        break
            if len(bindings) == 2 and matched_name:
                decision, reasons, refs = (
                    "confirmed",
                    ("Both records attest the same domain and name.",),
                    tuple(bindings),
                )
                break
    return EntityMatch(
        subject_id=left.id,
        candidate_id=right.id,
        kind="company",
        decision=decision,
        reasons=reasons,
        evidence=refs,
    )


def jobs(left: JobPosting, right: JobPosting) -> EntityMatch:
    if left.id == right.id:
        raise ValueError("A candidate must be a separate record.")
    decision: Decision = "unresolved"
    reasons = ("No comparable posting identifier.",)
    if left.company_id and right.company_id and left.company_id != right.company_id:
        decision, reasons = (
            "conflicting",
            ("The confirmed company identifiers differ.",),
        )
    elif left.canonical_url and right.canonical_url:
        try:
            same = validate_url(str(left.canonical_url)) == validate_url(
                str(right.canonical_url)
            )
        except ValueError:
            same = False
        if same:
            decision, reasons = (
                "suggested",
                ("Same canonical posting URL, pending source review.",),
            )
    if (
        decision == "unresolved"
        and left.company_name
        and (normalize_name(left.company_name), normalize_name(left.title))
        == (normalize_name(right.company_name), normalize_name(right.title))
    ):
        decision, reasons = (
            "suggested",
            ("Company and title agree, but vacancy identity is unproven.",),
        )
    return EntityMatch(
        subject_id=left.id,
        candidate_id=right.id,
        kind="job",
        decision=decision,
        reasons=reasons,
    )


def review(
    match: EntityMatch,
    action: Literal["confirm", "reject", "reverse"],
    reason: str,
    now: datetime,
    previous: MergeReview | None = None,
) -> MergeReview:
    if not reason.strip() or len(reason) > 300:
        raise ValueError("A bounded review reason is required.")
    if action == "confirm" and (match.decision != "confirmed" or not match.evidence):
        raise ValueError("Confirmation requires supported identity evidence.")
    if action == "reverse" and (
        not previous or previous.match != match or previous.action == "reverse"
    ):
        raise ValueError("A reversal must reference the original decision.")
    return MergeReview(
        match=match,
        action=action,
        reason=reason.strip(),
        reviewed_at=now,
        reverses=previous.id if action == "reverse" and previous else None,
    )
