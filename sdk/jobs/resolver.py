"""Classify public job references without fetching their content."""

import ipaddress
import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sdk.core.enums import JobSource
from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobInput

type Access = Literal["public_api", "user_content_required", "requires_assessment"]
TRACKING = frozenset({"gclid", "fbclid", "gh_src", "lever-source", "trk", "trackingid"})
HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
ID = re.compile(r"[A-Za-z0-9_-]{1,150}\Z")


class InvalidJobURL(ValueError):
    """A job URL cannot safely be used as a public HTTP reference."""


@dataclass(frozen=True, slots=True)
class Platform:
    name: str
    domains: tuple[str, ...]
    source: JobSource
    access: Access
    reference_pattern: str | None = None
    authorized_credentials_required: bool = False


PLATFORMS = (
    Platform(
        "greenhouse",
        ("boards.greenhouse.io", "job-boards.greenhouse.io"),
        JobSource.ATS,
        "public_api",
        r"/(?P<board>[\w-]+)/jobs/(?P<job>[0-9]+)",
    ),
    Platform(
        "lever",
        ("jobs.lever.co", "jobs.eu.lever.co"),
        JobSource.ATS,
        "public_api",
        r"/(?P<board>[\w-]+)/(?P<job>[\w-]+)(?:/apply)?",
    ),
    Platform(
        "ashby",
        ("jobs.ashbyhq.com",),
        JobSource.ATS,
        "public_api",
        r"/(?P<board>[\w-]+)/(?P<job>[\w-]+)(?:/application)?",
    ),
    Platform(
        "linkedin",
        ("linkedin.com",),
        JobSource.JOB_BOARD,
        "user_content_required",
        r"/jobs/view/(?:[^/]*-)?(?P<job>[0-9]+)",
        True,
    ),
    Platform(
        "indeed",
        ("indeed.com", "indeed.co.in"),
        JobSource.JOB_BOARD,
        "user_content_required",
        authorized_credentials_required=True,
    ),
    Platform("naukri", ("naukri.com",), JobSource.JOB_BOARD, "user_content_required"),
    Platform(
        "wellfound", ("wellfound.com",), JobSource.JOB_BOARD, "user_content_required"
    ),
    Platform("workday", ("myworkdayjobs.com",), JobSource.ATS, "user_content_required"),
    Platform(
        "smartrecruiters",
        ("smartrecruiters.com",),
        JobSource.ATS,
        "user_content_required",
    ),
    Platform("workable", ("workable.com",), JobSource.ATS, "user_content_required"),
    Platform(
        "oracle_recruiting",
        ("oraclecloud.com",),
        JobSource.ATS,
        "user_content_required",
    ),
    Platform(
        "successfactors",
        ("successfactors.com", "successfactors.eu"),
        JobSource.ATS,
        "user_content_required",
    ),
    Platform(
        "government",
        ("usajobs.gov", "ncs.gov.in", "civilservicejobs.service.gov.uk"),
        JobSource.JOB_BOARD,
        "user_content_required",
    ),
    Platform("official_careers", (), JobSource.CAREERS_SITE, "requires_assessment"),
    Platform("generic", (), JobSource.UNKNOWN, "requires_assessment"),
)


class ResolvedInput(DomainModel):
    input_type: Literal["job_url", "pasted_text", "company_role"]
    platform: str
    source: JobSource
    original_url: str | None = None
    canonical_url: str | None = None
    external_job_id: str | None = None
    board_id: str | None = None
    access: Access
    limitations: tuple[str, ...] = ()


def validate_url(value: str) -> str:
    if (
        len(value) > 4096
        or re.search(r"[\x00-\x20\x7f\\]", value)
        or re.search(r"%(?![0-9a-fA-F]{2})", value)
    ):
        raise InvalidJobURL("Invalid public job URL.")
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").rstrip(".").encode("idna").decode().lower()
        if (
            parts.scheme not in {"https", "http"}
            or not host
            or parts.username is not None
            or parts.port not in {None, {"https": 443, "http": 80}[parts.scheme]}
        ):
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError
        labels = host.split(".")
        if (
            len(host) > 253
            or len(labels) < 2
            or labels[-1].isdigit()
            or labels[-1] in {"local", "localhost", "internal", "onion"}
            or any(not HOST_LABEL.fullmatch(label) for label in labels)
        ):
            raise ValueError
        query = [
            (key, item)
            for key, item in parse_qsl(
                parts.query, keep_blank_values=True, max_num_fields=100
            )
            if not (key.lower().startswith("utm_") or key.lower() in TRACKING)
        ]
    except (ValueError, UnicodeError):
        raise InvalidJobURL("Invalid public job URL.") from None
    return urlunsplit((parts.scheme, host, parts.path or "/", urlencode(query), ""))


def belongs(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def resolve(
    data: JobInput, *, approved_careers_hosts: tuple[str, ...] = ()
) -> ResolvedInput:
    if data.url is None:
        return ResolvedInput(
            input_type="pasted_text" if data.description else "company_role",
            platform="user_provided",
            source=JobSource.USER_PROVIDED,
            access="user_content_required",
        )
    canonical = validate_url(str(data.url))
    parts = urlsplit(canonical)
    host = parts.hostname or ""
    platform = next(
        (
            entry
            for entry in PLATFORMS
            if any(belongs(host, domain) for domain in entry.domains)
        ),
        PLATFORMS[-2] if host in approved_careers_hosts else PLATFORMS[-1],
    )
    matched = (
        re.fullmatch(platform.reference_pattern, parts.path.rstrip("/"), re.ASCII)
        if platform.reference_pattern
        else None
    )
    groups = matched.groupdict() if matched else {}
    job = groups.get("job")
    board = groups.get("board")
    if platform.name == "indeed":
        job = dict(parse_qsl(parts.query)).get("jk")
    job = job if job and ID.fullmatch(job) else None
    board = board if board and ID.fullmatch(board) else None
    access = (
        platform.access
        if platform.access != "public_api" or (job and board)
        else "requires_assessment"
    )
    return ResolvedInput(
        input_type="job_url",
        platform=platform.name,
        source=platform.source,
        original_url=str(data.url),
        canonical_url=canonical,
        external_job_id=job,
        board_id=board,
        access=access,
        limitations=()
        if access == "public_api"
        else ("Supply permitted posting content or pasted details.",),
    )
