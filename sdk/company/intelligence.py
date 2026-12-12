"""Build a limited company profile from previously verified observations."""

from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from sdk.company.entity_resolution import permitted_record
from sdk.core.enums import ClaimCategory, ResolutionStatus, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.models.companies import CompanyIdentity
from sdk.core.models.evidence import EvidenceRecord, EvidenceReference
from sdk.core.validation import SourceUrl, UtcTimestamp

FACT_FIELDS = frozenset(
    {
        "industry",
        "description",
        "products",
        "headquarters",
        "operating_regions",
        "business_unit",
        "recruitment_process",
        "technology",
        "public_vacancy",
    }
)


class CompanyFact(DomainModel):
    field: str
    value: str
    evidence: EvidenceReference


class CompanyProfile(DomainModel):
    company_id: UUID
    observed_name: str | None
    official_name: str | None = None
    official_domains: tuple[str, ...] = ()
    careers_url: SourceUrl | None = None
    departments: tuple[str, ...] = ()
    relationship_labels: tuple[str, ...] = ()
    technology_statements: tuple[str, ...] = ()
    facts: tuple[CompanyFact, ...] = ()
    status: Literal["partial", "confirmed_scope"]
    assessed_at: UtcTimestamp
    evidence: tuple[EvidenceReference, ...] = ()
    information_gaps: tuple[str, ...] = ()


def profile(
    company: CompanyIdentity, records: tuple[EvidenceRecord, ...], now: datetime
) -> CompanyProfile:
    usable = {
        record.reference(): record
        for record in records
        if record.claim.subject_id == company.id
        and record.source.source_type == SourceType.OFFICIAL_SITE
        and permitted_record(record, now, age_days=90)
    }
    identity = tuple(
        ref
        for ref in company.evidence
        if ref in usable
        and usable[ref].claim.category == ClaimCategory.COMPANY_IDENTITY
    )
    confirmed = company.status == ResolutionStatus.CONFIRMED and bool(identity)
    domains = tuple(
        item.hostname
        for item in company.domains
        if confirmed
        and item.status == ResolutionStatus.CONFIRMED
        and any(
            ref in usable
            and urlsplit(str(usable[ref].source.url)).hostname == item.hostname
            and usable[ref].claim.category
            in {ClaimCategory.COMPANY_IDENTITY, ClaimCategory.DOMAIN_OWNERSHIP}
            for ref in item.evidence
        )
    )
    careers = company.careers_url
    if careers and not any(
        str(careers) == str(usable[ref].source.url)
        or str(careers) in (usable[ref].excerpt or "").split()
        for ref in identity
    ):
        careers = None
    departments = tuple(
        item.name
        for item in company.departments
        if confirmed
        and any(
            ref in usable and f"Department: {item.name}" == usable[ref].claim.statement
            for ref in item.evidence
        )
    )
    links = tuple(
        item.relationship.value
        for item in company.relationships
        if confirmed
        and item.status == ResolutionStatus.CONFIRMED
        and any(
            ref in usable
            and usable[ref].claim.statement
            == f"{item.relationship.value} relationship to {item.related_company_id}"
            for ref in item.evidence
        )
    )
    technologies = tuple(
        record.claim.statement.removeprefix("Technology observation: ")
        for record in usable.values()
        if confirmed
        and record.claim.statement.startswith("Technology observation: ")
        and record.claim.category == ClaimCategory.COMPANY_IDENTITY
    )
    facts: list[CompanyFact] = []
    for ref, record in usable.items():
        field, _, value = record.claim.statement.removeprefix(
            "Company fact "
        ).partition(": ")
        if (
            confirmed
            and record.claim.statement.startswith("Company fact ")
            and record.claim.category == ClaimCategory.COMPANY_IDENTITY
            and urlsplit(str(record.source.url)).hostname in domains
            and field in FACT_FIELDS
            and value
            and len(value) <= 300
        ):
            facts.append(CompanyFact(field=field, value=value, evidence=ref))
    gaps = tuple(
        name
        for name, value in (
            ("identity", confirmed),
            ("official domains", domains),
            ("careers", careers),
            ("departments", departments),
            ("technology", technologies),
            ("organizational relationships", links),
        )
        if not value
    )
    return CompanyProfile(
        company_id=company.id,
        observed_name=company.official_name,
        official_name=company.official_name if confirmed else None,
        official_domains=domains,
        careers_url=careers if confirmed else None,
        departments=departments,
        relationship_labels=links,
        technology_statements=technologies,
        facts=tuple(facts),
        status="confirmed_scope" if confirmed and domains else "partial",
        assessed_at=now,
        evidence=tuple(usable) if confirmed else (),
        information_gaps=gaps,
    )
