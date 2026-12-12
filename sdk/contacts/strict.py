"""Versioned decisions over independent evidence and technical observations."""

from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from sdk.contacts.ownership import ContactOwnership
from sdk.contacts.technical import TechnicalValidation
from sdk.core.enums import DeliverabilityStatus, EvidenceStatus
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference

type Decision = Literal[
    "verified_organization",
    "verified_vacancy",
    "conflicting",
    "stale",
    "unsupported",
    "ownership_only",
    "invalid",
    "accept_all",
]


class StrictDecision(DomainModel):
    route_id: UUID
    outcome: Decision
    evidence: tuple[EvidenceReference, ...] = ()
    policy_version: str = "1"

    @property
    def eligible(self) -> bool:
        return self.outcome in {"verified_organization", "verified_vacancy"}


def decide(
    owner: ContactOwnership,
    technical: TechnicalValidation | None,
    now: datetime,
    vacancy_id: UUID | None = None,
) -> StrictDecision:
    item = owner.assessment
    proof = tuple(
        dict.fromkeys(item.ownership.evidence + item.ownership.contradictions)
    )
    outcome: Decision
    if owner.state == "conflicting" or item.ownership.contradictions:
        outcome = "conflicting"
    elif owner.state == "stale":
        outcome = "stale"
    elif (
        owner.state != "authoritative"
        or owner.purpose == "unknown"
        or not item.has_supported_ownership
        or not proof
        or item.freshness.status != EvidenceStatus.SUPPORTED
    ):
        outcome = "unsupported"
    elif (
        technical is None
        or technical.route_id != item.route_id
        or not timedelta() <= now - technical.assessed_at <= timedelta(hours=24)
    ):
        outcome = "ownership_only"
    elif (
        technical.syntax_valid is False
        or technical.routing in {"null_mx", "no_domain", "no_route"}
        or technical.deliverability.status == DeliverabilityStatus.INVALID
    ):
        outcome = "invalid"
    elif technical.deliverability.status == DeliverabilityStatus.ACCEPT_ALL:
        outcome = "accept_all"
    elif (
        technical.syntax_valid is True
        and technical.routing in {"mx", "implicit_mx"}
        and technical.deliverability.status == DeliverabilityStatus.VALID
        and technical.deliverability.checked_at is not None
        and timedelta()
        <= now - technical.deliverability.checked_at
        <= timedelta(hours=24)
    ):
        outcome = (
            "verified_vacancy"
            if vacancy_id and any(ref.job_id == vacancy_id for ref in proof)
            else "verified_organization"
        )
    else:
        outcome = "ownership_only"
    return StrictDecision(route_id=item.route_id, outcome=outcome, evidence=proof)
