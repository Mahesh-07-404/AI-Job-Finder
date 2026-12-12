"""Locate bounded, inert document sections and traceable public links."""

import re
from datetime import datetime
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from pydantic import HttpUrl

from sdk.core.enums import SourcePermission, SourceType
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceSource, SourcePolicy
from sdk.jobs.resolver import validate_url

EXCLUDED = frozenset(
    {
        "script",
        "style",
        "noscript",
        "iframe",
        "svg",
        "template",
        "nav",
        "footer",
        "form",
    }
)
BLOCKS = frozenset({"p", "div", "li", "section", "article", "br", "tr"})
HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


class TextSection(DomainModel):
    locator: str
    text: str
    heading: str | None = None


class WebExtraction(DomainModel):
    source: EvidenceSource
    title: str | None = None
    metadata: dict[str, str] = {}
    source_bytes: int = 0
    sections: tuple[TextSection, ...] = ()
    links: tuple[HttpUrl, ...] = ()
    limitations: tuple[str, ...] = ()


class VisibleContent(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.excluded: list[str] = []
        self.head: str | None = None
        self.heading_parts: list[str] = []
        self.title: str | None = None
        self.label: str | None = None
        self.parts: list[str] = []
        self.sections: list[TextSection] = []
        self.hrefs: list[str] = []
        self.metadata: dict[str, str] = {}

    def _section(self) -> None:
        text = " ".join("".join(self.parts).split()).strip()
        if text and len(self.sections) < 100:
            self.sections.append(
                TextSection(
                    locator=f"html:section:{len(self.sections) + 1}",
                    text=text[:8000],
                    heading=self.label,
                )
            )
        self.parts.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in EXCLUDED:
            self.excluded.append(tag)
        if self.excluded:
            return
        if tag in HEADINGS or tag == "title":
            self._section()
            self.head = tag
            self.heading_parts.clear()
        elif tag in BLOCKS:
            self.parts.append(" ")
        elif tag == "meta":
            values = dict(attrs)
            name = values.get("property") or values.get("name")
            content = values.get("content")
            if content and name in {
                "description",
                "og:title",
                "og:description",
                "og:type",
            }:
                self.metadata.setdefault(name, redact_addresses(content[:500]))
        elif tag == "a" and len(self.hrefs) < 100:
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)

    def handle_endtag(self, tag: str) -> None:
        if self.excluded:
            if self.excluded[-1] == tag:
                self.excluded.pop()
            return
        if self.head == tag:
            name = " ".join("".join(self.heading_parts).split())[:300] or None
            if tag == "title":
                self.title = name
            else:
                self.label = name
            self.head = None
        elif tag in BLOCKS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.excluded:
            if self.head:
                self.heading_parts.append(data)
            else:
                self.parts.append(data)

    def result(self) -> tuple[TextSection, ...]:
        self._section()
        return tuple(self.sections)


def redact_addresses(value: str) -> str:
    return re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[address omitted]", value)


def extract_html(
    html: str, url: str, observed_at: datetime, policy: SourcePolicy
) -> WebExtraction:
    if policy.permission != SourcePermission.PERMITTED or not policy.basis:
        raise ValueError("Web extraction requires recorded source permission.")
    canonical = validate_url(url)
    parser = VisibleContent()
    parser.feed(html[:5_000_000])
    parser.close()
    links: dict[str, HttpUrl] = {}
    for href in parser.hrefs:
        try:
            link = validate_url(urljoin(canonical, href))
        except ValueError:
            continue
        if urlsplit(link).hostname == urlsplit(canonical).hostname:
            links.setdefault(link, HttpUrl(link))
    sections = tuple(
        item.model_copy(update={"text": redact_addresses(item.text)})
        for item in parser.result()
    )
    limitations = []
    if not sections:
        limitations.append("No extractable visible text.")
    if parser.title and parser.metadata.get("og:title", parser.title) != parser.title:
        limitations.append("HTML title and Open Graph title differ.")
    return WebExtraction(
        source=EvidenceSource(
            url=HttpUrl(canonical),
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=observed_at,
            content_hash=sha256(html.encode()).hexdigest(),
            title=parser.title,
            policy=policy,
        ),
        title=parser.title,
        metadata=parser.metadata,
        source_bytes=len(html.encode()),
        sections=sections,
        links=tuple(links.values()),
        limitations=tuple(limitations),
    )
