import asyncio
from datetime import UTC, datetime

import httpx

from providers.search.web import WebSearchAdapter
from sdk.core.context import ExecutionContext
from sdk.core.models.research import ResearchBudget
from sdk.research.search import SearchGateway, organization_queries


def test_search_budget_filters_and_no_snippet_evidence() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.host == "api.search.brave.com"
            assert request.headers["X-Subscription-Token"] == "synthetic"
            return httpx.Response(
                200,
                json={
                    "web": {
                        "results": [
                            {
                                "url": "https://example.org/careers",
                                "title": "Careers",
                                "description": "not evidence",
                            },
                            {"url": "https://example.org.evil.example.net/careers"},
                        ]
                    }
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gateway = SearchGateway(
                WebSearchAdapter("brave", "synthetic", client),
                max_queries=2,
                max_results=10,
                timeout=2,
            )
            result = await gateway.discover(
                organization_queries("Fictional Labs", "example.org"),
                ExecutionContext(
                    started_at=datetime.now(UTC),
                    budget=ResearchBudget(
                        max_requests=1,
                        max_sources=10,
                        max_tokens=100,
                        max_duration_seconds=2,
                    ),
                ),
                ("example.org",),
            )
            assert result.requests == 1 and result.status == "partial"
            assert len(result.candidates) == 1
            assert result.candidates[0].excerpt is None

    asyncio.run(run())
