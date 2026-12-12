"""Deterministic extraction from posting metadata, HTML and pasted descriptions."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from html.parser import HTMLParser
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobInput
from sdk.jobs.resolver import ResolvedInput, validate_url


class Extraction(DomainModel):
    fields: dict[str, Any]
    locators: dict[str, str]
    observed_at: datetime
    source_url: str | None = None
    content_hash: str | None = None
    cached: bool = False
    origin: Literal["user_provided", "official_page", "posting_api"]
    outcome: Literal["complete", "partial", "unavailable"]
    limitations: tuple[str, ...] = ()


class PostingHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.capture = False
        self.text: list[str] = []
        self.metadata: list[str] = []
        self.meta: dict[str, str] = {}
        self.links: list[tuple[str, str]] = []
        self.anchor: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        options = dict(attrs)
        if tag == "a" and options.get("href") and len(self.links) < 100:
            self.anchor = (options["href"] or "", [])
        if tag in {"script", "style", "nav", "footer", "aside", "noscript"}:
            self.hidden += 1
            if tag == "script" and options.get("type") == "application/ld+json":
                self.capture = True
                self.metadata.append("")
        if tag == "meta":
            key = options.get("property") or options.get("name")
            content = options.get("content")
            if key and content:
                self.meta.setdefault(key, content)
        if tag in {"p", "li", "h1", "h2", "h3", "div", "br", "section"}:
            self.text.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.anchor:
            href, label = self.anchor
            self.links.append((href, " ".join("".join(label).casefold().split())))
            self.anchor = None
        if tag in {"script", "style", "nav", "footer", "aside", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "script":
            self.capture = False
        if tag in {"p", "li", "h1", "h2", "h3", "div", "section"}:
            self.text.append("\n")

    def handle_data(self, data: str) -> None:
        if self.anchor:
            self.anchor[1].append(data)
        if self.capture:
            self.metadata[-1] += data
        elif not self.hidden:
            self.text.append(data)


def visible(text: str) -> str:
    parser = PostingHTML()
    parser.feed(text)
    return "\n".join(
        part
        for line in "".join(parser.text).splitlines()
        if (part := " ".join(line.split()))
    )[:60000]


def _posting(node: object, depth: int = 0) -> list[dict[str, Any]]:
    if depth > 8:
        return []
    if isinstance(node, list):
        return [item for child in node[:100] for item in _posting(child, depth + 1)]
    if isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or isinstance(kind, list) and "JobPosting" in kind:
            return [node]
        return _posting(node.get("@graph"), depth + 1)
    return []


LABELS = {
    "title": "title",
    "job title": "title",
    "company": "company",
    "recruitment agency": "agency",
    "staffing agency": "agency",
    "employer": "company",
    "location": "location",
    "locations": "location",
    "workplace": "workplace",
    "employment type": "employment",
    "job type": "employment",
    "salary": "salary",
    "compensation": "salary",
    "experience": "experience",
    "department": "department",
    "required skills": "skills",
    "skills": "skills",
    "preferred skills": "preferred_skills",
    "responsibilities": "responsibilities",
    "education": "education",
    "required qualifications": "qualifications",
    "preferred qualifications": "preferred",
    "application url": "apply_url",
    "application instructions": "application_instructions",
}
SCHEMA = {
    "title": "title",
    "description": "description",
    "jobLocation": "location",
    "jobLocationType": "workplace",
    "employmentType": "employment",
    "baseSalary": "salary",
    "datePosted": "published",
    "validThrough": "expiration",
    "responsibilities": "responsibilities",
    "qualifications": "qualifications",
    "skills": "skills",
    "experienceRequirements": "experience",
    "educationRequirements": "education",
    "applicantLocationRequirements": "applicant_locations",
    "identifier": "identifier",
    "applicationUrl": "apply_url",
}


def _text_fields(text: str) -> tuple[dict[str, Any], dict[str, str]]:
    fields: dict[str, Any] = {"description": text[:60000]}
    locators = {"description": "text:description"}
    active: str | None = None
    for line in text.splitlines()[:2000]:
        label, sep, value = line.strip().partition(":")
        key = LABELS.get(label.strip().casefold())
        if key and (sep or not value):
            active = key
            if value.strip():
                fields.setdefault(key, value.strip()[:2000])
                locators.setdefault(key, "text:" + label)
        elif (
            active
            in {
                "responsibilities",
                "skills",
                "preferred_skills",
                "qualifications",
                "preferred",
            }
            and line.strip()
        ):
            fields[active] = (
                str(fields.get(active, "")) + "\n" + line.strip()
            ).strip()[:4000]
            locators.setdefault(active, "text:" + active)
    return fields, locators


def extract(
    data: JobInput,
    resolved: ResolvedInput,
    *,
    body: str | None = None,
    page_url: str | None = None,
    api_data: dict[str, Any] | None = None,
    observed_at: datetime | None = None,
) -> Extraction:
    fields: dict[str, Any] = {}
    locators: dict[str, str] = {}
    limitations: list[str] = []
    origin: Literal["user_provided", "official_page", "posting_api"] = "user_provided"
    raw = data.description or ""
    if api_data is not None:
        origin = "posting_api"
        fields = api_data.copy()
        locators = {key: "api:" + key for key in fields}
        raw = json.dumps(api_data, sort_keys=True)
    elif body is not None and page_url is not None:
        origin = "official_page"
        parser = PostingHTML()
        parser.feed(body)
        raw = body
        postings = []
        for entry in parser.metadata[:30]:
            try:
                postings.extend(_posting(json.loads(entry)))
            except (ValueError, RecursionError):
                continue
        if len(postings) == 1:
            item = postings[0]
            fields.update(
                {key: item[prop] for prop, key in SCHEMA.items() if item.get(prop)}
            )
            organization = item.get("hiringOrganization")
            if isinstance(organization, dict):
                if organization.get("name"):
                    fields["company"] = organization["name"]
                if organization.get("sameAs"):
                    fields["company_website_claim"] = organization["sameAs"]
            locators = {key: "json_ld:" + key for key in fields}
            for href, label in parser.links:
                if label not in {"careers", "view all jobs", "current openings"}:
                    continue
                try:
                    link = validate_url(urljoin(page_url, href))
                except ValueError:
                    continue
                if urlsplit(link).hostname == urlsplit(page_url).hostname:
                    fields["careers_route"] = link
                    locators["careers_route"] = "html:careers_link"
                    break
            if isinstance(fields.get("description"), str):
                fields["description"] = visible(fields["description"])
            if parser.meta.get("og:title") and parser.meta["og:title"] != fields.get(
                "title"
            ):
                limitations.append(
                    "Page title metadata differs from the structured job title."
                )
        elif len(postings) > 1:
            limitations.append("Multiple job postings appear on this page.")
        if not fields.get("description") and len(postings) <= 1:
            fallback = visible(raw)
            if fallback:
                fields["description"] = fallback
                locators["description"] = "html:visible_content"
    elif data.description:
        fields, locators = _text_fields(data.description)
    if origin == "user_provided":
        for key, value in (("title", data.job_title), ("company", data.company_name)):
            if value and key not in fields:
                fields[key] = value
                locators[key] = "input:" + key
        limitations.extend(resolved.limitations)
        if fields:
            limitations.append(
                "User-provided information does not establish vacancy freshness."
            )
    fields = {key: value for key, value in fields.items() if value}
    for key in ("title", "company", "description", "apply_url"):
        if not fields.get(key):
            limitations.append("Missing " + key.replace("_", " ") + ".")
    return Extraction(
        fields=fields,
        locators={key: locators[key] for key in fields},
        observed_at=observed_at or datetime.now(UTC),
        source_url=page_url,
        content_hash=sha256(raw.encode()).hexdigest() if raw else None,
        origin=origin,
        outcome="complete"
        if fields and not limitations
        else "partial"
        if fields
        else "unavailable",
        limitations=tuple(limitations),
    )
