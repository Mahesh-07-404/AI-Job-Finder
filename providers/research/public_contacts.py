"""Retrieve permitted recruitment pages and recognize labeled role mailbox links."""

import re
from datetime import UTC, datetime
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

from pydantic import HttpUrl, ValidationError

from providers.jobs.public_ats import SourceUnavailable, retrieve_official
from sdk.contacts.providers import (
    ContactRequest,
    ContactResponse,
    PublishedContact,
    organizational_address,
)
from sdk.core.context import ExecutionContext
from sdk.core.enums import SourcePermission, SourceType
from sdk.core.models.evidence import EvidenceSource, SourcePolicy
from sdk.jobs.resolver import PLATFORMS, belongs, validate_url

PURPOSE = re.compile(
    r"^(?:email (?:job )?applications?|submit (?:job )?applications? by email|"
    r"apply by email|email (?:the )?"
    r"(?:recruitment|recruiting|careers|talent acquisition) team|"
    r"(?:recruitment|careers|talent acquisition) email)$",
    re.I,
)
BLOCKED = frozenset(
    {
        "script",
        "style",
        "template",
        "noscript",
        "iframe",
        "nav",
        "footer",
        "code",
        "pre",
    }
)
PUBLIC_LABEL = re.compile(r"^[\w\s@.()&-]{1,150}$")


class MailtoLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ignored: list[str] = []
        self.active: str | None = None
        self.label: list[str] = []
        self.links: list[tuple[str, str, int]] = []
        self.link_number = 0
        self.visible_addresses: list[tuple[str, str, int]] = []
        self.text_number = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag in BLOCKED or (
            tag not in {"br", "img", "input", "meta", "link", "hr"}
            and (
                "hidden" in values
                or values.get("aria-hidden") == "true"
                or re.search(
                    r"display:\s*none|visibility:\s*hidden",
                    values.get("style") or "",
                    re.I,
                )
            )
        ):
            self.ignored.append(tag)
        if not self.ignored and tag == "a":
            self.link_number += 1
            self.active = (
                None
                if values.get("aria-hidden") == "true" or "hidden" in values
                else values.get("href")
            )
            self.label.clear()

    def handle_data(self, data: str) -> None:
        if self.active and not self.ignored and len(self.label) < 20:
            self.label.append(data[:150])
        elif not self.ignored and len(self.visible_addresses) < 50:
            self.text_number += 1
            label, separator, value = " ".join(data.split()).partition(": ")
            if separator and PURPOSE.fullmatch(label) and 1 <= len(value) <= 254:
                self.visible_addresses.append((value, label, self.text_number))

    def handle_endtag(self, tag: str) -> None:
        if self.ignored:
            if self.ignored[-1] == tag:
                self.ignored.pop()
        elif tag == "a" and self.active:
            href = self.active
            self.active = None
            text = " ".join("".join(self.label).split())
            if (
                href.lower().startswith("mailto:")
                and len(self.links) < 50
                and len(href) <= 320
            ):
                self.links.append((href, text, self.link_number))


def published_contacts(
    request: ContactRequest,
    body: str,
    source: EvidenceSource,
) -> tuple[PublishedContact, ...]:
    parser = MailtoLinks()
    parser.feed(body)
    parser.close()
    contacts = []
    candidates = [
        (unquote(href[7:]), label, f"html:mailto:{index}", "labeled_mailto")
        for href, label, index in parser.links
        if not any(value in href for value in "?&#,;")
    ] + [
        (address, label, f"html:published_text:{index}", "labeled_text")
        for address, label, index in parser.visible_addresses
    ]
    for address, label, locator, method in candidates:
        if not PUBLIC_LABEL.fullmatch(label) or not PURPOSE.fullmatch(label):
            continue
        if (
            not organizational_address(address, request.official_host)
            or label.casefold() == address.casefold()
        ):
            continue
        try:
            contacts.append(
                PublishedContact.model_validate(
                    {
                        "address": address,
                        "company_id": request.company_id,
                        "job_id": request.job_id,
                        "purpose": "applications"
                        if re.search(r"\b(?:apply|applications?)\b", label, re.I)
                        else "recruitment",
                        "source": source,
                        "locator": locator,
                        "method": method,
                    }
                )
            )
        except ValidationError:
            continue
    return tuple(contacts)


class OfficialRecruitmentProvider:
    def __init__(
        self, hosts: tuple[str, ...], *, timeout: int, max_bytes: int, redirects: int
    ) -> None:
        self.hosts = frozenset(hosts)
        self.timeout, self.max_bytes, self.redirects = timeout, max_bytes, redirects

    async def collect(
        self, request: ContactRequest, context: ExecutionContext
    ) -> ContactResponse:
        url = validate_url(str(request.url))
        host = urlsplit(url).hostname or ""
        if (
            urlsplit(url).scheme != "https"
            or urlsplit(url).query
            or host not in self.hosts
            or host != request.official_host
            or not context.budget
            or context.cancellation_requested
            or self.redirects + 1 > context.budget.max_requests
            or any(
                belongs(host, domain)
                for platform in PLATFORMS
                for domain in platform.domains
            )
        ):
            return ContactResponse(state="unsupported")
        try:
            body, final_url = await retrieve_official(
                url,
                timeout_seconds=min(self.timeout, context.budget.max_duration_seconds),
                max_bytes=self.max_bytes,
                redirects=self.redirects,
            )
        except SourceUnavailable:
            return ContactResponse(
                state="unavailable", request_allowance=self.redirects + 1
            )
        if final_url != url:
            return ContactResponse(
                state="unsupported", request_allowance=self.redirects + 1
            )
        observed = datetime.now(UTC)
        source = EvidenceSource(
            url=HttpUrl(final_url),
            source_type=SourceType.JOB_POSTING
            if request.job_id
            else SourceType.OFFICIAL_SITE,
            retrieved_at=observed,
            content_hash=sha256(body.encode()).hexdigest(),
            policy=SourcePolicy(
                permission=SourcePermission.PERMITTED,
                basis="Operator approved exact first-party recruitment host.",
                checked_at=observed,
            ),
        )
        findings = published_contacts(request, body, source)
        return ContactResponse(
            state="found" if findings else "not_found",
            observations=findings,
            request_allowance=self.redirects + 1,
        )
