"""Bounded DNS and optional ZeroBounce responses. No SMTP connection."""

import asyncio
import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol

import dns.asyncresolver
import dns.exception
import dns.resolver
import httpx

from sdk.contacts.technical import Routing
from sdk.core.enums import DeliverabilityStatus
from sdk.core.models.verification import DeliverabilityAssessment


class DnsOutcome(StrEnum):
    ANSWER = "answer"
    NO_RECORDS = "no_records"
    MISSING = "missing"
    TEMPORARY = "temporary"


class DnsLookup(Protocol):
    async def __call__(
        self, domain: str, record_type: str, /
    ) -> tuple[DnsOutcome, tuple[str, ...]]: ...


class DNSMailRouting:
    def __init__(self, timeout: float = 3, lookup: DnsLookup | None = None) -> None:
        self.timeout = timeout
        self.lookup = lookup or self._lookup

    async def _lookup(
        self, domain: str, record_type: str
    ) -> tuple[DnsOutcome, tuple[str, ...]]:
        try:
            response = await dns.asyncresolver.resolve(
                domain.rstrip(".") + ".",
                record_type,
                lifetime=self.timeout,
                search=False,
            )
            return DnsOutcome.ANSWER, tuple(str(item) for item in response)
        except dns.resolver.NXDOMAIN:
            return DnsOutcome.MISSING, ()
        except dns.resolver.NoAnswer:
            return DnsOutcome.NO_RECORDS, ()
        except (dns.exception.DNSException, OSError):
            return DnsOutcome.TEMPORARY, ()

    async def assess(self, domain: str) -> Routing:
        try:
            async with asyncio.timeout(self.timeout):
                status, values = await self.lookup(domain, "MX")
                if status == DnsOutcome.ANSWER:
                    if values == ("0 .",):
                        return "null_mx"
                    return (
                        "inconclusive"
                        if not values or any(v.endswith(" .") for v in values)
                        else "mx"
                    )
                if status == DnsOutcome.MISSING:
                    return "no_domain"
                if status == DnsOutcome.TEMPORARY:
                    return "temporary_failure"
                addresses = await asyncio.gather(
                    self.lookup(domain, "A"), self.lookup(domain, "AAAA")
                )
                if any(
                    state == DnsOutcome.ANSWER and records
                    for state, records in addresses
                ):
                    return "implicit_mx"
                return (
                    "temporary_failure"
                    if any(state == DnsOutcome.TEMPORARY for state, _ in addresses)
                    else "no_route"
                )
        except TimeoutError:
            return "temporary_failure"


def mailbox_status(payload: object, mailbox: str) -> DeliverabilityStatus:
    if not isinstance(payload, dict):
        return DeliverabilityStatus.PROVIDER_UNAVAILABLE
    candidates = payload.get("email_batch")
    if (
        payload.get("errors")
        or not isinstance(candidates, list)
        or len(candidates) != 1
    ):
        return DeliverabilityStatus.PROVIDER_UNAVAILABLE
    item = candidates[0]
    if not isinstance(item, dict) or not isinstance(item.get("address"), str):
        return DeliverabilityStatus.PROVIDER_UNAVAILABLE
    if item["address"].casefold() != mailbox.casefold():
        return DeliverabilityStatus.PROVIDER_UNAVAILABLE
    if item.get("status") == "catch-all" or item.get("catchall_domain") is True:
        return DeliverabilityStatus.ACCEPT_ALL
    if item.get("status") == "valid" and item.get("sub_status") in {"", "role_based"}:
        return DeliverabilityStatus.VALID
    if item.get("status") in {"invalid", "spamtrap", "abuse", "do_not_mail"}:
        return DeliverabilityStatus.INVALID
    return DeliverabilityStatus.UNKNOWN


class ZeroBounceMailboxProvider:
    def __init__(self, key: str, timeout: int, client: httpx.AsyncClient) -> None:
        self.key, self.timeout, self.client = key, timeout, client

    async def assess(self, mailbox: str) -> DeliverabilityAssessment:
        status = DeliverabilityStatus.PROVIDER_UNAVAILABLE
        try:
            async with asyncio.timeout(self.timeout):
                async with self.client.stream(
                    "POST",
                    "https://api.zerobounce.net/v2/validatebatch",
                    json={
                        "api_key": self.key,
                        "email_batch": [{"email_address": mailbox}],
                        "activity_data": False,
                        "verify_plus": False,
                    },
                    follow_redirects=False,
                ) as response:
                    response.raise_for_status()
                    body = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=4096):
                        if len(body) + len(chunk) > 32_768:
                            raise ValueError
                        body.extend(chunk)
                status = mailbox_status(json.loads(body), mailbox)
        except (TimeoutError, httpx.HTTPError, ValueError):
            pass
        return DeliverabilityAssessment(
            status=status,
            provider_id="zerobounce",
            checked_at=datetime.now(UTC),
        )
