"""Separate domain routing from individual mailbox observations."""

from typing import Literal, Protocol
from uuid import UUID

from sdk.core.models.base import DomainModel
from sdk.core.models.verification import DeliverabilityAssessment
from sdk.core.validation import UtcTimestamp

type Routing = Literal[
    "mx",
    "implicit_mx",
    "null_mx",
    "no_domain",
    "no_route",
    "temporary_failure",
    "inconclusive",
    "not_checked",
]


class TechnicalValidation(DomainModel):
    route_id: UUID
    routing: Routing = "not_checked"
    syntax_valid: bool | None = None
    deliverability: DeliverabilityAssessment
    assessed_at: UtcTimestamp
    limitations: tuple[str, ...] = ()
    cached: bool = False


class MailRoutingProvider(Protocol):
    async def assess(self, domain: str) -> Routing: ...


class MailboxProvider(Protocol):
    async def assess(self, mailbox: str) -> DeliverabilityAssessment: ...
