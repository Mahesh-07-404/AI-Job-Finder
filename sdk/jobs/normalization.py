"""Normalize explicit vacancy facts into the established job model."""

import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid4, uuid5

from pydantic import HttpUrl

from sdk.core.enums import EmploymentType, JobSource, JobStatus, WorkplaceType
from sdk.core.models.jobs import JobLocation, JobPosting, JobRequirements, SalaryRange
from sdk.jobs.extraction import Extraction
from sdk.jobs.resolver import ResolvedInput, validate_url

ALIASES = {"js": "JavaScript", "postgres": "PostgreSQL", "k8s": "Kubernetes"}


def clean(value: object, limit: int = 1000) -> str | None:
    if not isinstance(value, str):
        return None
    # Job analysis retains posting details without collecting contact addresses.
    normalized = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[address omitted]", value)
    return normalized.strip()[:limit] or None


def title(value: str) -> str:
    normalized = " ".join(value.split())
    for pattern, replacement in (
        (r"\bSr\.?(?=\s|$)", "Senior"),
        (r"\bJr\.?(?=\s|$)", "Junior"),
        (r"\bEng\.(?=\s|$)", "Engineer"),
        (r"\bDev(?=\s|$)", "Developer"),
        (r"^SDE[-\s]+", "Software Development Engineer "),
        (r"\s+L([1-9])$", r" — Level \1"),
    ):
        normalized = re.sub(pattern, replacement, normalized, flags=re.IGNORECASE)
    return normalized


def skills(value: object) -> tuple[str, ...]:
    entries = (
        value
        if isinstance(value, list)
        else re.split(r"[,;\n]", value)
        if isinstance(value, str)
        else []
    )
    normalized: dict[str, str] = {}
    for item in entries[:100]:
        original = clean(item, 120)
        if original:
            original = original.lstrip("-• ").strip()
            if original:
                name = ALIASES.get(original.casefold(), original)
                normalized.setdefault(name.casefold(), name)
    return tuple(normalized.values())


def locations(value: object) -> tuple[JobLocation, ...]:
    entries = value if isinstance(value, list) else [value]
    result = []
    for item in entries[:25]:
        if isinstance(item, dict):
            address = item.get("address", item)
            if not isinstance(address, dict):
                continue
            country = address.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name")
            loc = JobLocation(
                city=clean(address.get("addressLocality")),
                region=clean(address.get("addressRegion")),
                country=clean(country),
                description=clean(item.get("name")),
            )
        elif text := clean(item):
            loc = JobLocation(description=text)
        else:
            continue
        if any((loc.city, loc.region, loc.country, loc.description)):
            result.append(loc)
    return tuple(result)


def timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value)
    except ValueError:
        return None
    if result.tzinfo:
        return result.astimezone(UTC)
    return (
        result.replace(tzinfo=UTC)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        else None
    )


def salary(value: object) -> SalaryRange | None:
    minimum: Any = None
    maximum: Any = None
    period = None
    if isinstance(value, dict) and isinstance(value.get("value"), dict):
        amounts = value["value"]
        currency = clean(value.get("currency"))
        minimum = amounts.get("minValue", amounts.get("value"))
        maximum = amounts.get("maxValue", amounts.get("value"))
        period = clean(amounts.get("unitText"))
    elif isinstance(value, str) and (
        matched := re.fullmatch(
            r"(?:₹|INR\s*)\s*(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*LPA",
            value.strip(),
            re.IGNORECASE,
        )
    ):
        currency, period = "INR", "annual"
        minimum, maximum = (Decimal(part) * 100000 for part in matched.groups())
    else:
        return None
    if not currency or not re.fullmatch(r"[A-Z]{3}", currency):
        return None
    if period:
        period = {"year": "annual", "month": "monthly", "hour": "hourly"}.get(
            period.lower(), period.lower()
        )
    try:
        return SalaryRange(
            currency=currency,
            period=period,
            minimum=Decimal(str(minimum)) if minimum is not None else None,
            maximum=Decimal(str(maximum)) if maximum is not None else None,
        )
    except (InvalidOperation, ValueError):
        return None


def normalize(ref: ResolvedInput, observed: Extraction) -> JobPosting | None:
    fields = observed.fields
    raw_title = clean(fields.get("title"), 300)
    if not raw_title:
        return None
    employment = fields.get("employment")
    if isinstance(employment, list):
        employment = employment[0] if len(employment) == 1 else None
    employment_key = re.sub(r"[\s_-]+", "", (clean(employment) or "").lower())
    work = (clean(fields.get("workplace")) or "").casefold()
    work_key = re.split(r"\s+within\s+|\s+in\s+", work, maxsplit=1)[0]
    experience_value = fields.get("experience")
    experience = clean(experience_value) or ""
    numbers = re.search(
        r"\b(\d{1,2})\s*(?:[-–]\s*(\d{1,2}))?\s*(?:\+\s*)?(years?|months?)\b",
        experience,
        re.I,
    )
    minimum = maximum = None
    if numbers:
        factor = 12 if numbers[3].lower().startswith("year") else 1
        minimum = int(numbers[1]) * factor
        if numbers[2] and int(numbers[2]) >= int(numbers[1]):
            maximum = int(numbers[2]) * factor
    elif isinstance(experience_value, dict):
        months = experience_value.get("monthsOfExperience")
        if (
            isinstance(months, int)
            and not isinstance(months, bool)
            and 0 <= months <= 1200
        ):
            minimum = months
    apply = clean(fields.get("apply_url"), 2048)
    try:
        apply = (
            validate_url(apply)
            if apply and observed.origin != "user_provided"
            else None
        )
    except ValueError:
        apply = None
    expires = timestamp(fields.get("expiration"))
    status = JobStatus.UNKNOWN
    if observed.origin != "user_provided":
        if expires and expires < observed.observed_at:
            status = JobStatus.EXPIRED
        elif observed.origin == "posting_api" and not observed.cached:
            status = JobStatus.OPEN
    found_locations = locations(fields.get("location"))
    raw_salary = clean(fields.get("salary"))
    key = ref.canonical_url
    if ref.external_job_id and ref.board_id and ref.access == "public_api":
        region = urlsplit(ref.canonical_url or "").hostname or ""
        region = ":eu" if region == "jobs.eu.lever.co" else ""
        key = f"job:{ref.platform}{region}:{ref.board_id}:{ref.external_job_id}"
    if not key and observed.content_hash:
        key = (
            f"pasted:{observed.content_hash}:{raw_title}:{clean(fields.get('company'))}"
        )
    job_id = uuid5(NAMESPACE_URL, key) if key else uuid4()
    return JobPosting(
        id=job_id,
        title=title(raw_title),
        raw_title=raw_title,
        source_platform=ref.platform,
        company_name=clean(fields.get("company"), 300),
        source=ref.source,
        external_id=ref.external_job_id if ref.source != JobSource.UNKNOWN else None,
        original_url=HttpUrl(ref.original_url) if ref.original_url else None,
        canonical_url=HttpUrl(ref.canonical_url) if ref.canonical_url else None,
        official_application_url=HttpUrl(apply) if apply else None,
        department=clean(fields.get("department")),
        description=clean(fields.get("description"), 60000),
        responsibilities=clean(fields.get("responsibilities"), 4000),
        qualifications=clean(fields.get("qualifications"), 4000),
        education=clean(fields.get("education"), 4000),
        requirements=JobRequirements(
            skills=skills(fields.get("skills")),
            preferred_skills=skills(fields.get("preferred_skills")),
            minimum_experience_months=minimum,
            maximum_experience_months=maximum,
            fresher_eligible=True
            if re.search(r"\bfreshers?\s+(?:welcome|eligible)\b", experience, re.I)
            else None,
        ),
        employment_type={
            "fulltime": EmploymentType.FULL_TIME,
            "parttime": EmploymentType.PART_TIME,
            "internship": EmploymentType.INTERNSHIP,
            "intern": EmploymentType.INTERNSHIP,
            "contract": EmploymentType.CONTRACT,
            "contractor": EmploymentType.CONTRACT,
            "temporary": EmploymentType.TEMPORARY,
            "freelance": EmploymentType.FREELANCE,
            "apprenticeship": EmploymentType.APPRENTICESHIP,
        }.get(employment_key, EmploymentType.UNKNOWN),
        workplace_type={
            "remote": WorkplaceType.REMOTE,
            "telecommute": WorkplaceType.REMOTE,
            "onsite": WorkplaceType.ONSITE,
            "on-site": WorkplaceType.ONSITE,
            "hybrid": WorkplaceType.HYBRID,
        }.get(work_key, WorkplaceType.UNKNOWN),
        location=found_locations[0] if found_locations else None,
        locations=found_locations,
        remote_eligibility=locations(fields.get("applicant_locations"))
        or (
            (JobLocation(description=work),)
            if work_key == "remote" and work != work_key
            else ()
        ),
        salary=salary(fields.get("salary")),
        raw_salary=raw_salary,
        published_at=timestamp(fields.get("published")),
        expires_at=expires,
        first_observed_at=observed.observed_at,
        last_observed_at=observed.observed_at,
        last_verified_at=observed.observed_at if status == JobStatus.OPEN else None,
        status=status,
    )
