import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from providers.search.web import WebSearchAdapter
from sdk.core.context import ExecutionContext
from sdk.core.interfaces.providers import SearchRequest
from sdk.core.models.research import ResearchBudget
from sdk.core.results import Failure, Success


@pytest.mark.parametrize("code", [200, 429, 503])
def test_tavily_response_and_failure_are_provider_independent(code: int) -> None:
    async def run() -> None:
        async def respond(request: httpx.Request) -> httpx.Response:
            assert request.url.host == "api.tavily.com"
            assert request.headers["Authorization"] == "Bearer fixture"
            return httpx.Response(code, json={"results": []})

        context = ExecutionContext(
            started_at=datetime.now(UTC),
            budget=ResearchBudget(
                max_requests=1, max_sources=2, max_tokens=20, max_duration_seconds=2
            ),
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            result = await WebSearchAdapter("tavily", "fixture", client).search(
                SearchRequest(query="Example official careers", max_results=2), context
            )
        if code == 200:
            assert isinstance(result, Success) and not result.data
        else:
            assert isinstance(result, Failure) and result.error.retryable

    asyncio.run(run())
