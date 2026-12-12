"""Independently review structured route findings against current evidence."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from sdk.company.entity_resolution import permitted_record
from sdk.contacts.ownership import PREFIXES
from sdk.core.enums import ClaimCategory, EvidenceStatus, SourcePermission, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord, EvidenceReference
from sdk.core.models.recruitment import RecruitmentRoute


class Finding(DomainModel):
    route_id: UUID
    citations: tuple[EvidenceReference, ...]


class FindingReview(DomainModel):
    route_id: UUID
    accepted: bool
    citations: tuple[EvidenceReference, ...] = ()
    reason: Literal[
        "supported",
        "scope_mismatch",
        "missing_or_unsupported_citation",
        "contradictory_evidence",
    ]


def review(
    finding: Finding,
    route: RecruitmentRoute | None,
    records: tuple[EvidenceRecord, ...],
    job_id: UUID,
    company_id: UUID | None,
    now: datetime,
) -> FindingReview:
    if (
        route is None
        or route.id != finding.route_id
        or company_id is None
        or route.company_id != company_id
        or route.job_id not in (None, job_id)
    ):
        return FindingReview(
            route_id=finding.route_id, accepted=False, reason="scope_mismatch"
        )
    if route.email:
        category = ClaimCategory.CONTACT_OWNERSHIP
        statements = {f"{prefix}: {route.email}" for prefix in PREFIXES.values()}
    else:
        category = ClaimCategory.RECRUITMENT_ROUTE
        statements = {f"Official application URL: {route.url}"}
    matching = tuple(
        record
        for record in records
        if record.claim.subject_id == route.id
        and record.claim.job_id in (None, job_id)
        and record.claim.category == category
        and record.claim.statement in statements
    )
    if any(
        record.status == EvidenceStatus.CONFLICTING
        and record.source.policy.permission == SourcePermission.PERMITTED
        and record.source.source_type
        in {SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING}
        and now - timedelta(days=30)
        <= record.source.retrieved_at
        <= record.observed_at
        <= now
        and (
            record.source.policy.retention_until is None
            or record.source.policy.retention_until > now
        )
        for record in matching
    ):
        return FindingReview(
            route_id=route.id, accepted=False, reason="contradictory_evidence"
        )
    valid = {
        record.reference()
        for record in matching
        if permitted_record(record, now, age_days=30)
    }
    accepted = bool(finding.citations) and set(finding.citations) <= valid.intersection(
        route.evidence
    )
    return FindingReview(
        route_id=route.id,
        accepted=accepted,
        citations=finding.citations if accepted else (),
        reason="supported" if accepted else "missing_or_unsupported_citation",
    )
