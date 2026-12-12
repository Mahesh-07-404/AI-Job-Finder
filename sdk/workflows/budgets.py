"""Conservative upper-bound accounting for every task attempt."""

from decimal import Decimal

from sdk.core import ResearchBudget, ResearchUsage
from sdk.core.errors import BudgetExceededError


def reserve(
    usage: ResearchUsage, estimate: ResearchUsage, budget: ResearchBudget
) -> ResearchUsage:
    requests = (usage.requests_consumed or 0) + (estimate.requests_consumed or 0)
    sources = (usage.sources_retrieved or 0) + (estimate.sources_retrieved or 0)
    inputs = (usage.input_tokens or 0) + (estimate.input_tokens or 0)
    outputs = (usage.output_tokens or 0) + (estimate.output_tokens or 0)
    cost = (usage.estimated_cost or Decimal(0)) + (
        estimate.estimated_cost or Decimal(0)
    )
    if (
        requests > budget.max_requests
        or sources > budget.max_sources
        or inputs + outputs > budget.max_tokens
        or (budget.max_estimated_cost is not None and cost > budget.max_estimated_cost)
        or (estimate.currency is not None and estimate.currency != budget.currency)
    ):
        raise BudgetExceededError()
    return ResearchUsage(
        requests_consumed=requests,
        sources_retrieved=sources,
        input_tokens=inputs,
        output_tokens=outputs,
        estimated_cost=cost if budget.currency else None,
        currency=budget.currency,
    )
