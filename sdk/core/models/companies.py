"""Company resolution and evidence-backed organization relationships."""

from typing import Annotated, Self
from uuid import UUID, uuid4

from pydantic import Field, StringConstraints, model_validator

from sdk.core.enums import CompanyRelationshipType, ResolutionStatus
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference
from sdk.core.results import Result
from sdk.core.validation import SourceUrl, Text

type Hostname = Annotated[
    str,
    StringConstraints(
        to_lower=True,
        max_length=253,
        pattern=r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$",
    ),
]


class CompanyDomain(DomainModel):
    hostname: Hostname
    status: ResolutionStatus = ResolutionStatus.UNKNOWN
    evidence: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def require_confirmed_evidence(self) -> Self:
        if self.status == ResolutionStatus.CONFIRMED and not self.evidence:
            raise ValueError("Confirmed domains require evidence.")
        return self


class CompanyRelationship(DomainModel):
    related_company_id: UUID
    relationship: CompanyRelationshipType
    status: ResolutionStatus = ResolutionStatus.UNKNOWN
    evidence: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def require_confirmed_evidence(self) -> Self:
        if self.status == ResolutionStatus.CONFIRMED and not self.evidence:
            raise ValueError("Confirmed company relationships require evidence.")
        return self


class Department(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    name: Text
    evidence: tuple[EvidenceReference, ...] = ()


class CompanyIdentity(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    official_name: Text | None = None
    alternative_names: tuple[Text, ...] = ()
    domains: tuple[CompanyDomain, ...] = ()
    website: SourceUrl | None = None
    careers_url: SourceUrl | None = None
    relationships: tuple[CompanyRelationship, ...] = ()
    departments: tuple[Department, ...] = ()
    status: ResolutionStatus = ResolutionStatus.UNKNOWN
    evidence: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        if self.status == ResolutionStatus.CONFIRMED and not (
            self.official_name and self.evidence
        ):
            raise ValueError(
                "Confirmed companies require an official name and evidence."
            )
        if any(link.related_company_id == self.id for link in self.relationships):
            raise ValueError("Company relationships require a distinct organization.")
        return self


type CompanyResolutionResult = Result[tuple[CompanyIdentity, ...]]
