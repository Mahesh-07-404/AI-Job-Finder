"""Reuse the pinned HTTPS transport for explicitly approved organizational hosts."""

import asyncio
from datetime import UTC, datetime
from urllib.parse import urlsplit

from providers.jobs.public_ats import SourceUnavailable, retrieve_official
from sdk.core.enums import SourcePermission
from sdk.core.interfaces.providers import ContentRequest
from sdk.jobs.resolver import PLATFORMS, belongs, validate_url
from sdk.research.content import WebExtraction, extract_html


class ApprovedWebContent:
    def __init__(
        self,
        hosts: tuple[str, ...],
        *,
        max_bytes: int,
        redirects: int,
        timeout: float,
        concurrency: int,
    ) -> None:
        self.hosts = frozenset(hosts)
        self.max_bytes, self.redirects, self.timeout = max_bytes, redirects, timeout
        self._slots = asyncio.Semaphore(concurrency)
        self._host_slots = {host: asyncio.Semaphore(1) for host in self.hosts}

    async def retrieve(self, request: ContentRequest) -> WebExtraction:
        url = validate_url(str(request.url))
        parts = urlsplit(url)
        blocked = any(
            belongs(parts.hostname or "", domain)
            for entry in PLATFORMS
            if entry.access == "user_content_required"
            for domain in entry.domains
        )
        if (
            blocked
            or parts.scheme != "https"
            or parts.hostname not in self.hosts
            or request.policy.permission != SourcePermission.PERMITTED
            or not request.policy.basis
        ):
            raise SourceUnavailable("Content source is outside the approved scope.")
        assert parts.hostname is not None
        async with self._host_slots[parts.hostname], self._slots:
            body, final_url = await retrieve_official(
                url,
                timeout_seconds=self.timeout,
                max_bytes=self.max_bytes,
                redirects=self.redirects,
            )
        return extract_html(body, final_url, datetime.now(UTC), request.policy)
