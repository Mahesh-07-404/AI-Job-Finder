"""Bounded provider contract for public organizational recruitment sources."""

from typing import Literal, Protocol
from urllib.parse import urlsplit
from uuid import UUID

from sdk.core.context import ExecutionContext
from sdk.core.enums import SourcePermission, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceSource
from sdk.core.validation import EmailAddress, SourceUrl
from sdk.jobs.resolver import validate_url


class ContactRequest(DomainModel):
    company_id: UUID
    job_id: UUID | None = None
    official_host: str
    url: SourceUrl
    purpose: Literal["recruitment"] = "recruitment"


class PublishedContact(DomainModel):
    address: EmailAddress
    company_id: UUID
    job_id: UUID | None = None
    purpose: Literal["applications", "recruitment"]
    source: EvidenceSource
    locator: str
    method: Literal["labeled_mailto", "labeled_text"] = "labeled_mailto"


class ContactResponse(DomainModel):
    state: Literal["found", "not_found", "unsupported", "unavailable"]
    observations: tuple[PublishedContact, ...] = ()
    request_allowance: int = 0


class ContactProvider(Protocol):
    async def collect(
        self, request: ContactRequest, context: ExecutionContext
    ) -> ContactResponse: ...


ROLE_MAILBOXES = frozenset(
    {
        "careers",
        "jobs",
        "recruitment",
        "recruiting",
        "hiring",
        "talentacquisition",
        "talent-acquisition",
        "talent.acquisition",
    }
)


def organizational_address(address: str, host: str) -> bool:
    local, _, domain = address.rpartition("@")
    return local.casefold() in ROLE_MAILBOXES and domain.casefold() == host.casefold()


def capabilities() -> dict[str, str]:
    return {
        "official_recruitment_page": "implemented_fixture_tested",
        "employer_authorized_agency": "documentary_review_required",
        "commercial_contact_enrichment": "unsupported",
        "person_to_address_lookup": "unsupported",
    }


class ContactGateway:
    def __init__(
        self,
        provider: ContactProvider,
        approved_hosts: tuple[str, ...],
        max_requests: int,
    ) -> None:
        self.provider, self.approved_hosts, self.max_requests = (
            provider,
            frozenset(approved_hosts),
            max_requests,
        )

    async def collect(
        self, request: ContactRequest, context: ExecutionContext
    ) -> ContactResponse:
        try:
            canonical = validate_url(str(request.url))
        except ValueError:
            return ContactResponse(state="unsupported")
        if (
            not canonical.startswith("https://")
            or request.official_host not in self.approved_hosts
            or urlsplit(canonical).hostname != request.official_host
            or not context.budget
            or context.cancellation_requested
            or self.max_requests > context.budget.max_requests
        ):
            return ContactResponse(state="unsupported")
        batch = await self.provider.collect(request, context)
        if batch.request_allowance > self.max_requests:
            return ContactResponse(
                state="unavailable", request_allowance=self.max_requests
            )
        observations = []
        seen = set()
        for item in batch.observations[:20]:
            if (
                item.company_id != request.company_id
                or item.job_id != request.job_id
                or not item.source.url
                or str(item.source.url) != canonical
                or item.source.policy.permission != SourcePermission.PERMITTED
                or item.source.source_type
                not in {SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING}
                or not item.source.content_hash
                or not item.source.policy.basis
                or item.source.retrieved_at < context.started_at
                or not item.locator.startswith(("html:mailto:", "html:published_text:"))
                or not organizational_address(item.address, request.official_host)
                or item.address.casefold() in seen
            ):
                continue
            seen.add(item.address.casefold())
            observations.append(item)
        return ContactResponse(
            state="found"
            if observations
            else "not_found"
            if batch.state == "found"
            else batch.state,
            observations=tuple(observations),
            request_allowance=batch.request_allowance,
        )
