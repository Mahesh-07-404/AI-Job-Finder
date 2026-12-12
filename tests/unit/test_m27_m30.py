import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from providers.research.model_gateway import ModelGateway
from sdk.contacts.ownership import ContactOwnership
from sdk.contacts.strict import decide
from sdk.contacts.technical import TechnicalValidation
from sdk.core.enums import DeliverabilityStatus, EvidenceStatus
from sdk.core.models.evidence import EvidenceAssessment, EvidenceReference
from sdk.core.models.verification import (
    DeliverabilityAssessment,
    FreshnessAssessment,
    OwnershipAssessment,
    VerificationResult,
)
from sdk.research.diagnostic import FIXTURE, Proposal, diagnostic


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (DeliverabilityStatus.VALID, "verified_vacancy"),
        (DeliverabilityStatus.ACCEPT_ALL, "accept_all"),
        (DeliverabilityStatus.INVALID, "invalid"),
        (DeliverabilityStatus.UNKNOWN, "ownership_only"),
        (DeliverabilityStatus.PROVIDER_UNAVAILABLE, "ownership_only"),
    ],
)
def test_strict_decision_requires_fresh_matching_proof(
    status: DeliverabilityStatus, expected: str
) -> None:
    now = datetime.now(UTC)
    route, vacancy = uuid4(), uuid4()
    refs = (EvidenceReference(record_id=uuid4(), source_id=uuid4(), job_id=vacancy),)
    owner = ContactOwnership(
        company_id=uuid4(),
        state="authoritative",
        purpose="applications",
        assessment=VerificationResult(
            route_id=route,
            observed_at=now,
            provenance=EvidenceAssessment(
                status=EvidenceStatus.SUPPORTED, evidence=refs
            ),
            ownership=OwnershipAssessment(
                status=EvidenceStatus.SUPPORTED, evidence=refs
            ),
            freshness=FreshnessAssessment(
                status=EvidenceStatus.SUPPORTED, evidence=refs
            ),
        ),
    )
    check = TechnicalValidation(
        route_id=route,
        syntax_valid=True,
        routing="mx",
        assessed_at=now,
        deliverability=DeliverabilityAssessment(
            status=status,
            provider_id="fixture",
            checked_at=now,
        ),
    )
    assert decide(owner, check, now, vacancy).outcome == expected
    assert decide(owner, check, now + timedelta(days=2)).outcome == "ownership_only"
    assert (
        decide(owner.model_copy(update={"state": "conflicting"}), check, now).outcome
        == "conflicting"
    )
    assert (
        decide(owner.model_copy(update={"state": "unsupported"}), check, now).outcome
        == "unsupported"
    )


def test_diagnostic_rejects_foreign_resources_and_requires_review() -> None:
    async def exercise() -> None:
        async def foreign(_: bool) -> Proposal:
            return Proposal(tool="read_fixture", resource=uuid4())

        async def review(_: bool) -> Proposal:
            return Proposal(tool="request_review", resource=FIXTURE)

        assert (await diagnostic(foreign)).state == "denied"
        assert (await diagnostic(review)).state == "review_required"
        assert (
            await diagnostic(ModelGateway().proposal, 1)
        ).state == "budget_exhausted"

    asyncio.run(exercise())


@pytest.mark.parametrize("tool", ["read_fixture", "send"])
def test_structured_provider_enforces_schema_and_reports_usage(tool: str) -> None:
    async def exercise() -> None:
        def request(target: httpx.Request) -> httpx.Response:
            assert target.url.path == "/api/chat"
            proposal = '{"tool": "' + tool + '", "resource": "' + str(FIXTURE) + '"}'
            return httpx.Response(
                200,
                json={
                    "message": {"content": proposal},
                    "done": True,
                    "eval_count": 6,
                    "prompt_eval_count": 40,
                },
            )

        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(request)
        ) as client:
            gateway = ModelGateway(client, "fixture")
            result = await gateway.proposal(False)
            assert (result is not None) == (tool == "read_fixture")
            assert gateway.observed_usage
            assert gateway.observed_usage.input_tokens == 40
            assert gateway.observed_usage.output_tokens == 6

    asyncio.run(exercise())
