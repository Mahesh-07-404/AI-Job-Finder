"""Bounded query execution and discovery-only ranking."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

from sdk.core.context import ExecutionContext
from sdk.core.interfaces.providers import SearchHit, SearchProvider, SearchRequest
from sdk.core.models.base import DomainModel
from sdk.core.results import NotFound, Partial, Success
from sdk.jobs.resolver import belongs, validate_url


class DiscoveryBatch(DomainModel):
    candidates: tuple[SearchHit, ...] = ()
    requests: int = 0
    status: Literal["complete", "partial", "unavailable"] = "complete"


def organization_queries(name: str, official_host: str | None) -> tuple[str, ...]:
    # Search operators are constructed only from an independently confirmed host.
    label = " ".join(
        "".join(
            char if char.isalnum() or char in " &'." else " " for char in name[:160]
        ).split()
    )
    if not label:
        return ()
    if official_host:
        host = urlsplit(validate_url(f"https://{official_host}/")).hostname
        return (
            f'site:{host} "{label}" careers',
            f'site:{host} "{label}" official publications',
        )
    return (f'"{label}" official company careers',)


class SearchGateway:
    def __init__(
        self,
        provider: SearchProvider,
        *,
        max_queries: int,
        max_results: int,
        timeout: float,
    ) -> None:
        self.provider = provider
        self.max_queries = max_queries
        self.max_results = max_results
        self.timeout = timeout

    async def discover(
        self,
        queries: Sequence[str],
        context: ExecutionContext,
        approved_domains: tuple[str, ...] = (),
    ) -> DiscoveryBatch:
        budget = context.budget
        if not budget or context.cancellation_requested:
            return DiscoveryBatch(status="unavailable")
        candidates: dict[str, SearchHit] = {}
        available = min(self.max_queries, budget.max_requests)
        result_limit = min(self.max_results, budget.max_sources)
        selected = tuple(dict.fromkeys(queries))[:available]
        deadline = min(self.timeout, budget.max_duration_seconds)
        requests = 0
        failed = len(selected) < len(set(queries))
        try:
            async with asyncio.timeout(deadline):
                for query in selected:
                    if not 0 < len(query) <= 400:
                        failed = True
                        continue
                    requests += 1
                    response = await self.provider.search(
                        SearchRequest(
                            query=query,
                            max_results=result_limit,
                            approved_domains=approved_domains,
                        ),
                        context,
                    )
                    if isinstance(response, NotFound):
                        continue
                    if not isinstance(response, (Success, Partial)):
                        failed = True
                        continue
                    failed |= isinstance(response, Partial)
                    for hit in response.data[:result_limit]:
                        try:
                            url = validate_url(str(hit.url))
                        except ValueError:
                            continue
                        host = urlsplit(url).hostname or ""
                        if approved_domains and not any(
                            belongs(host, domain) for domain in approved_domains
                        ):
                            continue
                        candidates.setdefault(
                            url,
                            hit.model_copy(
                                update={
                                    "observed_at": hit.observed_at or datetime.now(UTC),
                                }
                            ),
                        )
        except TimeoutError:
            failed = True
        return DiscoveryBatch(
            candidates=tuple(candidates.values())[:result_limit],
            requests=requests,
            status="partial"
            if failed and candidates
            else "unavailable"
            if failed
            else "complete",
        )
