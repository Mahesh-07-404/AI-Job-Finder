"""Resolve an employer only from a traceable organizational association."""

import re
from typing import Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from pydantic import HttpUrl

from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    ResolutionStatus,
    SourcePermission,
    SourceType,
)
from sdk.core.models.base import DomainModel
from sdk.core.models.companies import (
    CompanyDomain,
    CompanyIdentity,
    CompanyRelationship,
)
from sdk.core.models.evidence import EvidenceRecord
from sdk.jobs.resolver import PLATFORMS, belongs, validate_url


class CompanyResolution(DomainModel):
    state: Literal[
        "confirmed", "partial", "ambiguous", "conflicting", "not_found", "unverified"
    ]
    employer: CompanyIdentity | None = None
    candidates: tuple[CompanyIdentity, ...] = ()
    limitations: tuple[str, ...] = ()


class EmployerObservation(DomainModel):
    """A trusted observation from a permitted official source."""

    company_name: str
    website: str
    careers_url: str | None = None
    linked_job_url: str
    role: Literal["direct", "agency", "parent", "subsidiary", "brand"] = "direct"
    evidence: EvidenceRecord
    relationships: tuple[CompanyRelationship, ...] = ()
    relationship_evidence: tuple[EvidenceRecord, ...] = ()


def _name(value: str) -> str:
    return " ".join(value.casefold().split())


def _host(url: str) -> str:
    return urlsplit(validate_url(url)).hostname or ""


def _identity(
    item: EmployerObservation,
    job_url: str,
    company_name: str,
) -> CompanyIdentity | None:
    record = item.evidence
    if (
        record.status != EvidenceStatus.SUPPORTED
        or record.source.source_type != SourceType.OFFICIAL_SITE
        or record.source.policy.permission != SourcePermission.PERMITTED
        or record.claim.category != ClaimCategory.COMPANY_IDENTITY
        or not record.source.url
        or item.role not in {"direct", "subsidiary", "brand"}
        or _name(item.company_name) != _name(company_name)
        or validate_url(item.linked_job_url) != validate_url(job_url)
    ):
        return None
    website = validate_url(item.website)
    host = _host(website)
    if any(
        belongs(host, suffix) for platform in PLATFORMS for suffix in platform.domains
    ):
        return None
    source_url = str(record.source.url)
    if not belongs(_host(source_url), host):
        return None
    # The evidence statement binds the named employer to this exact vacancy.
    claimed_name, separator, claimed_job = record.claim.statement.partition(
        " hires for "
    )
    if (
        not separator
        or _name(claimed_name) != _name(item.company_name)
        or claimed_job != validate_url(job_url)
    ):
        return None
    uid = uuid5(NAMESPACE_URL, f"company:{host}:{_name(company_name)}")
    if record.claim.subject_id != uid:
        return None
    careers = validate_url(item.careers_url) if item.careers_url else None
    if (
        careers
        and careers != validate_url(source_url)
        and not re.search(
            r"\b" + re.escape(careers) + r"(?=\s|$)", record.excerpt or ""
        )
    ):
        careers = None
    allowed_relations = {
        observation.reference(): observation
        for observation in item.relationship_evidence
        if observation.claim.subject_id == uid
        and observation.claim.category == ClaimCategory.COMPANY_IDENTITY
        and observation.status == EvidenceStatus.SUPPORTED
        and observation.source.source_type == SourceType.OFFICIAL_SITE
        and observation.source.url
        and belongs(_host(str(observation.source.url)), host)
    }
    relationships = tuple(
        link
        for link in item.relationships
        if link.related_company_id != uid
        and link.evidence
        and all(
            ref in allowed_relations
            and allowed_relations[ref].claim.statement
            == f"{link.relationship.value} relationship to {link.related_company_id}"
            for ref in link.evidence
        )
    )
    proof = (record.reference(),)
    return CompanyIdentity(
        id=uid,
        official_name=item.company_name,
        status=ResolutionStatus.CONFIRMED,
        website=HttpUrl(website),
        careers_url=HttpUrl(careers) if careers else None,
        evidence=proof,
        domains=(
            CompanyDomain(
                hostname=host, status=ResolutionStatus.CONFIRMED, evidence=proof
            ),
        ),
        relationships=relationships,
    )


def resolve_company(
    name: str | None,
    job_url: str | None,
    *,
    observations: tuple[EmployerObservation, ...] = (),
    existing: tuple[CompanyIdentity, ...] = (),
    candidate_limit: int = 5,
) -> CompanyResolution:
    candidates = tuple(
        item
        for item in existing
        if name and item.official_name and _name(item.official_name) == _name(name)
    )[:candidate_limit]
    if any(item.role == "agency" for item in observations):
        return CompanyResolution(
            state="unverified",
            candidates=candidates,
            limitations=("An agency source does not establish the client employer.",),
        )
    if not name:
        return CompanyResolution(
            state="not_found", limitations=("Hiring organization was not supplied.",)
        )
    verified = {}
    if job_url:
        for item in observations[:candidate_limit]:
            try:
                match = _identity(item, job_url, name)
            except ValueError:
                continue
            if match:
                verified[match.id] = match
    if len(verified) > 1:
        return CompanyResolution(
            state="conflicting",
            candidates=tuple(verified.values()),
            limitations=("Official domain evidence conflicts.",),
        )
    if verified:
        return CompanyResolution(
            state="confirmed", employer=next(iter(verified.values()))
        )
    return CompanyResolution(
        state="ambiguous" if len(candidates) > 1 else "unverified",
        candidates=candidates,
        limitations=(
            "No permitted first-party evidence ties the organization to this vacancy.",
        ),
    )
