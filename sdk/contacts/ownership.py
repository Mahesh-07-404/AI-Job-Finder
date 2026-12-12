"""Assess organizational publication and ownership independently of deliverability."""

from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from sdk.company.entity_resolution import permitted_record
from sdk.company.intelligence import CompanyProfile
from sdk.contacts.providers import PublishedContact, organizational_address
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    SourcePermission,
    SourceType,
)
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceAssessment, EvidenceClaim, EvidenceRecord
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.core.models.verification import (
    FreshnessAssessment,
    OwnershipAssessment,
    VerificationResult,
)

PREFIXES = {
    "applications": "Published organizational mailbox for applications",
    "recruitment": "Published organizational mailbox for recruitment",
}


class ContactOwnership(DomainModel):
    company_id: UUID
    state: Literal["authoritative", "stale", "conflicting", "unsupported", "unknown"]
    purpose: Literal["applications", "recruitment", "unknown"] = "unknown"
    assessment: VerificationResult
    limitations: tuple[str, ...] = ()
    policy_version: str = "1"


class ContactPublication(DomainModel):
    route: RecruitmentRoute
    evidence: EvidenceRecord


def publication(observation: PublishedContact) -> ContactPublication:
    source = observation.source
    if (
        not source.url
        or source.url.scheme != "https"
        or source.source_type not in {SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING}
        or not source.content_hash
        or not organizational_address(observation.address, source.url.host or "")
        or not observation.locator.startswith(("html:mailto:", "html:published_text:"))
    ):
        raise ValueError(
            "Publication requires a permitted first-party organizational mailbox."
        )
    route_id = uuid5(
        NAMESPACE_URL,
        f"recruitment:{observation.company_id}:{observation.job_id}:{observation.address.casefold()}",
    )
    evidence = EvidenceRecord(
        claim=EvidenceClaim(
            category=ClaimCategory.CONTACT_OWNERSHIP,
            statement=f"{PREFIXES[observation.purpose]}: {observation.address}",
            subject_id=route_id,
            job_id=observation.job_id,
        ),
        source=observation.source,
        locator=observation.locator,
        observed_at=observation.source.retrieved_at,
        status=EvidenceStatus.SUPPORTED,
    )
    route = RecruitmentRoute(
        id=route_id,
        company_id=observation.company_id,
        job_id=observation.job_id,
        route_type=RecruitmentRouteType.RECRUITMENT_TEAM_EMAIL,
        email=observation.address,
        publication="published_for_recruitment",
        evidence=(evidence.reference(),),
    )
    return ContactPublication(route=route, evidence=evidence)


def ownership(
    route: RecruitmentRoute,
    profile: CompanyProfile | None,
    records: tuple[EvidenceRecord, ...],
    now: datetime,
) -> ContactOwnership:
    assessment = VerificationResult(route_id=route.id, observed_at=now)
    if (
        not route.email
        or not profile
        or profile.company_id != route.company_id
        or profile.status != "confirmed_scope"
        or not any(
            organizational_address(route.email, host)
            for host in profile.official_domains
        )
        or route.route_type != RecruitmentRouteType.RECRUITMENT_TEAM_EMAIL
    ):
        return ContactOwnership(
            company_id=route.company_id,
            state="unsupported",
            assessment=assessment,
            limitations=("Official organizational mailbox scope is not established.",),
        )
    address = route.email.casefold()
    accepted = []
    opposition = []
    outdated = False
    purposes: set[str] = set()
    for record in records:
        claim = record.claim
        if (
            claim.category != ClaimCategory.CONTACT_OWNERSHIP
            or claim.subject_id != route.id
            or claim.job_id != route.job_id
            or not record.source.url
            or record.source.source_type
            not in {SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING}
            or record.source.policy.permission != SourcePermission.PERMITTED
            or record.source.retrieved_at > record.observed_at
            or record.observed_at > now
            or urlsplit(str(record.source.url)).hostname not in profile.official_domains
            or not record.locator
            or not record.locator.startswith(("html:mailto:", "html:published_text:"))
        ):
            continue
        prefix, _, target = claim.statement.partition(": ")
        found = next(
            (name for name, expected in PREFIXES.items() if prefix == expected), None
        )
        if not found or target.casefold() != address:
            continue
        if now - record.source.retrieved_at > timedelta(days=30) or (
            record.source.policy.retention_until is not None
            and record.source.policy.retention_until <= now
        ):
            outdated |= record.status in {
                EvidenceStatus.SUPPORTED,
                EvidenceStatus.STALE,
            }
            continue
        if record.status == EvidenceStatus.CONFLICTING:
            opposition.append(record.reference())
        elif permitted_record(record, now, age_days=30) and record.source.content_hash:
            accepted.append(record.reference())
            purposes.add(found)
    refs = tuple(dict.fromkeys(accepted))
    if opposition:
        contrary = tuple(dict.fromkeys(opposition))
        assessment = assessment.model_copy(
            update={
                "ownership": OwnershipAssessment(
                    status=EvidenceStatus.CONFLICTING,
                    evidence=refs,
                    contradictions=contrary,
                ),
            }
        )
        return ContactOwnership(
            company_id=route.company_id, state="conflicting", assessment=assessment
        )
    if not refs:
        if outdated:
            assessment = assessment.model_copy(
                update={"freshness": FreshnessAssessment(status=EvidenceStatus.STALE)}
            )
        return ContactOwnership(
            company_id=route.company_id,
            state="stale" if outdated else "unknown",
            assessment=assessment,
            limitations=("No current authoritative publication.",),
        )
    purpose: Literal["applications", "recruitment"] = (
        "applications" if "applications" in purposes else "recruitment"
    )
    newest = max(
        record.source.retrieved_at for record in records if record.reference() in refs
    )
    assessment = assessment.model_copy(
        update={
            "provenance": EvidenceAssessment(
                status=EvidenceStatus.SUPPORTED, evidence=refs
            ),
            "ownership": OwnershipAssessment(
                status=EvidenceStatus.SUPPORTED, evidence=refs
            ),
            "freshness": FreshnessAssessment(
                status=EvidenceStatus.SUPPORTED,
                evidence=refs,
                last_seen_current_at=newest,
            ),
        }
    )
    return ContactOwnership(
        company_id=route.company_id,
        state="authoritative",
        purpose=purpose,
        assessment=assessment,
    )
