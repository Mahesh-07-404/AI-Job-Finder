"""Provider usage, cost observation and budget telemetry contracts."""

from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import model_validator

from sdk.core.models.base import DomainModel
from sdk.core.models.research import ResearchBudget, ResearchUsage
from sdk.core.validation import (
    Amount,
    Count,
    Currency,
    PositiveCount,
    Text,
    UtcTimestamp,
)
from sdk.observability.models import UsageOperation


class AIUsageObservation(DomainModel):
    """One provider-reported or provider-independent AI usage observation.

    Estimated costs require a pricing reference. Unknown usage remains None and
    is never coerced to zero. Reported provider-billed cost stays distinct.
    """

    provider_name: Text
    model_id: Text
    request_count: PositiveCount = 1
    input_tokens: Count | None = None
    output_tokens: Count | None = None
    cached_tokens: Count | None = None
    duration_ms: Count | None = None
    retry_count: Count = 0
    success: bool
    estimated_cost: Amount | None = None
    reported_cost: Amount | None = None
    currency: Currency = "USD"
    pricing_reference_version: Text | None = None
    observed_at: UtcTimestamp
    research_run_id: UUID | None = None

    @model_validator(mode="after")
    def validate_costs(self) -> Self:
        if self.estimated_cost is not None and not self.pricing_reference_version:
            raise ValueError("Estimated cost requires a pricing reference.")
        return self

    @property
    def usage_known(self) -> bool:
        return any(
            value is not None
            for value in (self.input_tokens, self.output_tokens, self.cached_tokens)
        )


class ResearchUsageObservation(DomainModel):
    provider_name: Text
    operation: UsageOperation
    request_count: Count = 1
    sources_retrieved: Count | None = None
    duration_ms: Count | None = None
    rate_limited: bool = False
    cache_hit: bool | None = None
    success: bool
    estimated_cost: Amount | None = None
    currency: Currency = "USD"
    pricing_reference_version: Text | None = None
    budget_consumed: Count | None = None
    observed_at: UtcTimestamp
    research_run_id: UUID | None = None

    @model_validator(mode="after")
    def validate_costs(self) -> Self:
        if self.estimated_cost is not None and not self.pricing_reference_version:
            raise ValueError("Estimated cost requires a pricing reference.")
        return self


class VerificationObservation(DomainModel):
    """Future verification outcomes. Not-found is truthful, not a failure."""

    provider_name: Text | None = None
    published_routes: Count = 0
    evidence_supported_routes: Count = 0
    unsupported_routes_excluded: Count = 0
    conflicting_observations: Count = 0
    unknown_deliverability: Count = 0
    provider_failures: Count = 0
    not_found_outcomes: Count = 0
    observed_at: UtcTimestamp
    research_run_id: UUID | None = None


def _float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def record_ai_usage(observation: AIUsageObservation) -> None:
    from sdk.observability.logger import get_logger
    from sdk.observability.metrics import get_metrics

    get_metrics().ai_usage(
        provider=observation.provider_name,
        model=observation.model_id,
        requests=observation.request_count,
        input_tokens=observation.input_tokens,
        output_tokens=observation.output_tokens,
        cached_tokens=observation.cached_tokens,
        duration_seconds=(
            None if observation.duration_ms is None else observation.duration_ms / 1000
        ),
        estimated_cost=_float(observation.estimated_cost),
        reported_cost=_float(observation.reported_cost),
        success=observation.success,
        retries=observation.retry_count,
    )
    get_logger("provider").info(
        "usage.ai.observed",
        provider_name=observation.provider_name,
        model_id=observation.model_id,
        request_count=observation.request_count,
        input_tokens=observation.input_tokens,
        output_tokens=observation.output_tokens,
        cached_tokens=observation.cached_tokens,
        duration_ms=observation.duration_ms,
        retry_count=observation.retry_count,
        status="success" if observation.success else "failure",
        estimated_cost_usd=(
            None
            if observation.estimated_cost is None
            else str(observation.estimated_cost)
        ),
        reported_cost_usd=(
            None
            if observation.reported_cost is None
            else str(observation.reported_cost)
        ),
        pricing_reference_version=observation.pricing_reference_version,
        usage_known=observation.usage_known,
        research_run_id=(
            None
            if observation.research_run_id is None
            else str(observation.research_run_id)
        ),
    )


def record_research_usage(observation: ResearchUsageObservation) -> None:
    from sdk.observability.logger import get_logger
    from sdk.observability.metrics import get_metrics

    get_metrics().research_usage(
        provider=observation.provider_name,
        operation=observation.operation.value,
        requests=observation.request_count,
        sources=observation.sources_retrieved,
        duration_seconds=(
            None if observation.duration_ms is None else observation.duration_ms / 1000
        ),
        rate_limited=observation.rate_limited,
        cache_hit=observation.cache_hit,
        success=observation.success,
        estimated_cost=_float(observation.estimated_cost),
    )
    get_logger("provider").info(
        "usage.research.observed",
        provider_name=observation.provider_name,
        operation=observation.operation.value,
        request_count=observation.request_count,
        sources_retrieved=observation.sources_retrieved,
        duration_ms=observation.duration_ms,
        rate_limited=observation.rate_limited,
        cache_hit=observation.cache_hit,
        status="success" if observation.success else "failure",
        estimated_cost_usd=(
            None
            if observation.estimated_cost is None
            else str(observation.estimated_cost)
        ),
        pricing_reference_version=observation.pricing_reference_version,
        budget_consumed=observation.budget_consumed,
        research_run_id=(
            None
            if observation.research_run_id is None
            else str(observation.research_run_id)
        ),
    )


def record_verification_usage(observation: VerificationObservation) -> None:
    from sdk.observability.logger import get_logger
    from sdk.observability.metrics import get_metrics

    get_metrics().verification_routes(
        published=observation.published_routes,
        evidence_supported=observation.evidence_supported_routes,
        unsupported=observation.unsupported_routes_excluded,
        conflicting=observation.conflicting_observations,
        unknown_deliverability=observation.unknown_deliverability,
        provider_failures=observation.provider_failures,
        not_found=observation.not_found_outcomes,
    )
    get_logger("provider").info(
        "usage.verification.observed",
        provider_name=observation.provider_name,
        published_routes=observation.published_routes,
        evidence_supported_routes=observation.evidence_supported_routes,
        unsupported_routes_excluded=observation.unsupported_routes_excluded,
        conflicting_observations=observation.conflicting_observations,
        unknown_deliverability=observation.unknown_deliverability,
        provider_failures=observation.provider_failures,
        not_found_outcomes=observation.not_found_outcomes,
        research_run_id=(
            None
            if observation.research_run_id is None
            else str(observation.research_run_id)
        ),
    )


def observe_budget(
    workflow: str,
    budget: ResearchBudget,
    usage: ResearchUsage,
) -> None:
    """Observe budget enforcement; the workflow remains the authority."""
    from sdk.observability.metrics import get_metrics

    metrics = get_metrics()
    tokens = (usage.input_tokens or 0) + (usage.output_tokens or 0)
    resources: tuple[tuple[str, float, float], ...] = (
        ("requests", float(budget.max_requests), float(usage.requests_consumed or 0)),
        ("sources", float(budget.max_sources), float(usage.sources_retrieved or 0)),
        ("tokens", float(budget.max_tokens), float(tokens)),
        (
            "duration",
            float(budget.max_duration_seconds),
            float(usage.elapsed_milliseconds or 0) / 1000,
        ),
        (
            "cost",
            float(budget.max_estimated_cost or 0),
            float(usage.estimated_cost or 0),
        ),
    )
    for resource, allocated, consumed in resources:
        if allocated <= 0:
            continue
        metrics.budget_observation(
            resource=resource,
            allocated=allocated,
            consumed=consumed,
            utilization=consumed / allocated,
        )


def budget_exhausted(workflow: str) -> None:
    from sdk.observability.logger import get_logger
    from sdk.observability.metrics import get_metrics

    get_metrics().budget_exhaustion(workflow)
    get_logger("workflow").warning(
        "execution.budget_exhausted",
        workflow=workflow,
        status="budget_exhausted",
        error_category="budget_exhaustion",
    )
