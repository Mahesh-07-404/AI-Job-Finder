"""Provider discovery metadata."""

from enum import StrEnum
from typing import Literal, Self

from pydantic import model_validator

from sdk.core.models.base import DomainModel
from sdk.core.validation import Text
from sdk.core.version import PROVIDER_CONTRACT_VERSION


class Capability(StrEnum):
    JOB_SOURCE = "job_source"
    SEARCH = "search"
    EXTRACT_CONTENT = "extract_content"
    RESOLVE_COMPANY = "resolve_company"
    RECRUITMENT_ROUTES = "recruitment_routes"
    EVIDENCE_STORAGE = "evidence_storage"
    CHECK_DELIVERABILITY = "check_deliverability"
    STRUCTURED_GENERATION = "structured_generation"
    EMBEDDINGS = "embeddings"
    WORKFLOW = "workflow"
    DOCUMENT_STORAGE = "document_storage"


class ProviderMetadata(DomainModel):
    provider_id: Text
    capabilities: tuple[Capability, ...]
    contract_version: Literal["1.0"] = PROVIDER_CONTRACT_VERSION

    @model_validator(mode="after")
    def validate_capabilities(self) -> Self:
        if not self.capabilities or len(set(self.capabilities)) != len(
            self.capabilities
        ):
            raise ValueError("Provider capabilities must be non-empty and unique.")
        return self
