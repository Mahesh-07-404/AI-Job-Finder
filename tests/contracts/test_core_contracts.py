import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from sdk.core import (
    DomainEvent,
    ExecutionContext,
    Failure,
    JobPosting,
    NotFound,
    Partial,
    Result,
    Success,
)
from sdk.core.errors import (
    ErrorContext,
    ErrorDetail,
    ErrorOperation,
    ProviderAuthenticationError,
    ProviderTimeoutError,
)
from sdk.core.events import JobEvent, JobEventData, ResearchEvent, ResearchEventData
from sdk.core.interfaces import (
    Capability,
    EvidenceRepository,
    LanguageModelProvider,
    ModelRequest,
    ModelResponse,
    ProviderMetadata,
    SearchHit,
    SearchProvider,
    SearchRequest,
)
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord
from sdk.core.models.research import ResearchUsage
from sdk.core.policies import Policy, PolicyDecision, PolicyOutcome, PolicyReason

NOW = datetime(2026, 12, 10, 7, tzinfo=UTC)


class InMemoryEvidence:
    metadata = ProviderMetadata(
        provider_id="memory",
        capabilities=(Capability.EVIDENCE_STORAGE,),
    )

    def __init__(self) -> None:
        self.records: dict[UUID, EvidenceRecord] = {}

    async def get(self, record_id: UUID) -> EvidenceRecord | None:
        return self.records.get(record_id)

    async def list_for_claim(self, claim_id: UUID) -> tuple[EvidenceRecord, ...]:
        return tuple(
            record for record in self.records.values() if record.claim.id == claim_id
        )

    async def append(self, record: EvidenceRecord) -> None:
        self.records[record.id] = record


class OfflineSearch:
    metadata = ProviderMetadata(
        provider_id="offline", capabilities=(Capability.SEARCH,)
    )

    async def search(
        self,
        request: SearchRequest,
        context: ExecutionContext,
    ) -> Result[tuple[SearchHit, ...]]:
        if context.cancellation_requested:
            raise asyncio.CancelledError
        return NotFound(reason="No fixture matched.")


class OfflineModel:
    metadata = ProviderMetadata(
        provider_id="offline_model",
        capabilities=(Capability.STRUCTURED_GENERATION,),
    )

    async def generate_structured[T: DomainModel](
        self,
        request: ModelRequest,
        response_type: type[ModelResponse[T]],
        context: ExecutionContext,
    ) -> Result[ModelResponse[T]]:
        return Success(
            data=response_type.model_validate(
                {
                    "output": {"overview": "Synthetic report"},
                    "model_id": "fixture",
                    "usage": {"output_tokens": 4},
                }
            ),
        )


class ModelPayload(DomainModel):
    overview: str


def test_provider_ports_and_cancellation() -> None:
    provider: SearchProvider = OfflineSearch()
    context = ExecutionContext(started_at=NOW)
    request = SearchRequest(query="Example Labs", max_results=2)
    assert provider.metadata.contract_version == "1.0"
    assert isinstance(asyncio.run(provider.search(request, context)), NotFound)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            provider.search(
                request,
                ExecutionContext(
                    started_at=NOW,
                    cancellation_requested=True,
                ),
            )
        )


def test_model_port_validates_requested_schema_and_preserves_usage() -> None:
    provider: LanguageModelProvider = OfflineModel()
    request = ModelRequest(
        task="summarize",
        instructions="Use fixture data.",
        input_text="Example",
        max_output_tokens=16,
    )
    output = asyncio.run(
        provider.generate_structured(
            request,
            ModelResponse[ModelPayload],
            ExecutionContext(started_at=NOW),
        )
    )
    assert isinstance(output, Success)
    assert (
        output.data.output.overview == "Synthetic report"
        and output.data.usage.output_tokens == 4
    )
    with pytest.raises(ValidationError):
        asyncio.run(
            provider.generate_structured(
                request,
                ModelResponse[JobPosting],
                ExecutionContext(started_at=NOW),
            )
        )


def test_repository_port_is_framework_independent() -> None:
    repository: EvidenceRepository = InMemoryEvidence()
    record = EvidenceRecord.model_validate(
        {
            "claim": {
                "category": "job",
                "statement": "Example vacancy.",
                "subject_id": uuid4(),
            },
            "source": {"source_type": "user_provided", "retrieved_at": NOW},
            "observed_at": NOW,
        }
    )
    assert asyncio.run(repository.get(record.id)) is None
    asyncio.run(repository.append(record))
    assert asyncio.run(repository.get(record.id)) == record
    assert asyncio.run(repository.list_for_claim(record.claim.id)) == (record,)


def test_error_wire_rejects_raw_sensitive_metadata() -> None:
    detail = ProviderTimeoutError(
        correlation_id=uuid4(),
        context=ErrorContext(operation=ErrorOperation.READ),
    ).detail
    serialized = detail.model_dump(mode="json")
    assert serialized["retryable"] is True
    assert ProviderAuthenticationError().detail.retryable is False
    assert ErrorDetail.model_validate_json(detail.model_dump_json()) == detail
    with pytest.raises(ValidationError) as error:
        ErrorDetail.model_validate(
            serialized | {"context": {"token": "secret-test-fixture"}}
        )
    assert "secret-test-fixture" not in str(error.value)
    with pytest.raises(ValidationError):
        ErrorDetail.model_validate(serialized | {"message": "raw provider exception"})
    with pytest.raises(ValidationError):
        ErrorDetail.model_validate(serialized | {"retryable": False})


def test_result_union_round_trips_all_outcomes() -> None:
    adapter = TypeAdapter(Result[JobPosting])
    job = JobPosting(title="Example Engineer", first_observed_at=NOW)
    for outcome in (
        Success[JobPosting](data=job),
        Partial[JobPosting](data=job, limitations=("No source.",)),
        NotFound(reason="No match."),
        Failure(error=ProviderTimeoutError().detail),
    ):
        assert adapter.validate_json(adapter.dump_json(outcome)) == outcome
    with pytest.raises(ValidationError):
        adapter.validate_python({"status": "partial", "data": job, "limitations": []})
    with pytest.raises(ValidationError):
        adapter.validate_python({"status": "not_found", "reason": "None", "data": job})


def test_event_discriminator_and_version_contract() -> None:
    adapter = TypeAdapter(DomainEvent)
    job_id = uuid4()
    event = JobEvent(
        event_type="job.resolved",
        correlation_id=uuid4(),
        aggregate_id=job_id,
        occurred_at=NOW,
        payload=JobEventData(job_id=job_id),
    )
    wire = adapter.dump_python(event, mode="json")
    assert adapter.validate_python(wire) == event
    assert wire["schema_version"] == "1.0" and wire["event_version"] == 1
    expected_types = {
        "job.resolved",
        "job.normalized",
        "company.resolved",
        "research.started",
        "research.completed",
        "research.partial",
        "research.failed",
        "research.cancelled",
        "evidence.recorded",
        "verification.completed",
        "report.generated",
        "draft.generated",
        "draft.updated",
        "application.status_changed",
    }
    assert set(adapter.json_schema()["discriminator"]["mapping"]) == expected_types
    for changes in (
        {"event_type": "email.sent"},
        {"event_version": 2},
        {"payload": {"id": job_id}},
    ):
        with pytest.raises(ValidationError):
            adapter.validate_python(wire | changes)
    with pytest.raises(ValidationError):
        ResearchEvent(
            event_type="research.failed",
            correlation_id=uuid4(),
            occurred_at=NOW,
            payload=ResearchEventData(run_id=uuid4()),
        )


def test_policy_ports_are_typed_and_explicit() -> None:
    class BudgetPolicy:
        def evaluate(
            self, subject: ResearchUsage, context: ExecutionContext
        ) -> PolicyDecision:
            return PolicyDecision(
                outcome=PolicyOutcome.ABSTAIN,
                reason=PolicyReason.INSUFFICIENT_EVIDENCE,
            )

    policy: Policy[ResearchUsage] = BudgetPolicy()
    verdict = policy.evaluate(ResearchUsage(), ExecutionContext(started_at=NOW))
    assert PolicyDecision.model_validate_json(verdict.model_dump_json()) == verdict
