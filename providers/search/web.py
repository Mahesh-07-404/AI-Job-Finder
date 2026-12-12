"""Search only the fixed documented Brave and Tavily API endpoints."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from sdk.core.context import ExecutionContext
from sdk.core.errors import (
    PolicyViolationError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from sdk.core.interfaces.metadata import Capability, ProviderMetadata
from sdk.core.interfaces.providers import SearchHit, SearchRequest
from sdk.core.results import Failure, Result, Success
from sdk.jobs.resolver import belongs, validate_url


class WebSearchAdapter:
    def __init__(
        self,
        provider: Literal["brave", "tavily"],
        key: str,
        client: httpx.AsyncClient,
        timeout: float = 20,
    ) -> None:
        self._provider, self._key, self._client, self._timeout = (
            provider,
            key,
            client,
            timeout,
        )
        self.metadata = ProviderMetadata(
            provider_id=provider, capabilities=(Capability.SEARCH,)
        )

    async def search(
        self,
        request: SearchRequest,
        context: ExecutionContext,
    ) -> Result[tuple[SearchHit, ...]]:
        if not self._key or not context.budget or context.cancellation_requested:
            return Failure(error=ProviderUnavailableError().detail)
        if self._provider == "tavily" and (
            request.country or request.language or request.freshness
        ):
            return Failure(error=PolicyViolationError().detail)
        count = min(request.max_results, context.budget.max_sources, 20)
        try:
            async with asyncio.timeout(
                min(self._timeout, context.budget.max_duration_seconds)
            ):
                if self._provider == "brave":
                    params: dict[str, str | int] = {"q": request.query, "count": count}
                    if request.country:
                        params["country"] = request.country.upper()
                    if request.language:
                        params["search_lang"] = request.language
                    if request.freshness:
                        params["freshness"] = {
                            "day": "pd",
                            "week": "pw",
                            "month": "pm",
                            "year": "py",
                        }[request.freshness]
                    options = self._client.stream(
                        "GET",
                        "https://api.search.brave.com/res/v1/web/search",
                        params=params,
                        headers={"X-Subscription-Token": self._key},
                        follow_redirects=False,
                    )
                else:
                    options = self._client.stream(
                        "POST",
                        "https://api.tavily.com/search",
                        json={
                            "query": request.query,
                            "max_results": count,
                            "search_depth": "basic",
                            "include_raw_content": False,
                        },
                        headers={"Authorization": f"Bearer {self._key}"},
                        follow_redirects=False,
                    )
                async with options as response:
                    response.raise_for_status()
                    if (
                        response.headers.get("content-type", "").split(";")[0]
                        != "application/json"
                    ):
                        return Failure(error=ProviderUnavailableError().detail)
                    buf = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=16384):
                        if len(buf) + len(chunk) > 750_000:
                            return Failure(error=ProviderUnavailableError().detail)
                        buf.extend(chunk)
                    payload = json.loads(buf)
        except TimeoutError:
            return Failure(error=ProviderTimeoutError().detail)
        except (ValueError, httpx.HTTPError, RecursionError):
            return Failure(error=ProviderUnavailableError().detail)
        if not isinstance(payload, dict):
            return Failure(error=ProviderUnavailableError().detail)
        envelope = payload.get("web", {}) if self._provider == "brave" else payload
        results = envelope.get("results", []) if isinstance(envelope, dict) else []
        if not isinstance(results, list):
            return Failure(error=ProviderUnavailableError().detail)
        hits = []
        now = datetime.now(UTC)
        for rank, item in enumerate(results[:count], 1):
            if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                continue
            try:
                canonical = validate_url(item["url"])
                host = urlsplit(canonical).hostname or ""
                if request.approved_domains and not any(
                    belongs(host, domain) for domain in request.approved_domains
                ):
                    continue
                hit = SearchHit.model_validate(
                    {
                        "url": canonical,
                        "provider": self._provider,
                        "title": item["title"][:300]
                        if isinstance(item.get("title"), str) and item["title"].strip()
                        else None,
                        "rank": rank,
                        "observed_at": now,
                    }
                )
            except (ValidationError, ValueError):
                continue
            hits.append(hit)
        return Success[tuple[SearchHit, ...]](data=tuple(hits))
