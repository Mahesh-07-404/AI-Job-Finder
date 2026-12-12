"""Bounded retrieval for three documented public job board APIs."""

import asyncio
import ipaddress
import json
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from sdk.jobs.extraction import visible
from sdk.jobs.resolver import ID, ResolvedInput, validate_url
from sdk.observability.metrics import get_metrics

API_HOSTS = frozenset(
    {"boards-api.greenhouse.io", "api.lever.co", "api.eu.lever.co", "api.ashbyhq.com"}
)


class SourceUnavailable(ValueError):
    """Expected unavailable or unsupported posting response."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class PostingResponse:
    fields: dict[str, Any]
    url: str


async def public_ip(host: str) -> str:
    rows = await asyncio.get_running_loop().getaddrinfo(
        host, 443, type=socket.SOCK_STREAM
    )
    addresses = [ipaddress.ip_address(str(row[4][0])) for row in rows]
    if not addresses or any(
        not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or isinstance(ip, ipaddress.IPv6Address)
        and ip.is_site_local
        for ip in addresses
    ):
        raise SourceUnavailable("The source destination is restricted.")
    return str(addresses[0])


async def _body(
    url: str, allowed_host: str, max_bytes: int, redirects: int, mime: str
) -> tuple[bytes, str]:
    for _ in range(redirects + 1):
        parts = urlsplit(validate_url(url))
        if parts.scheme != "https" or parts.hostname != allowed_host:
            raise SourceUnavailable(
                "The source redirected outside its approved API host."
            )
        ip = await public_ip(allowed_host)
        address = f"[{ip}]" if ":" in ip else ip
        pinned_url = urlunsplit(parts._replace(netloc=address))
        get_metrics().job_source_request(
            "ats" if allowed_host in API_HOSTS else "official"
        )
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False) as client:
            async with client.stream(
                "GET",
                pinned_url,
                headers={
                    "Host": allowed_host,
                    "Accept": mime,
                    "Accept-Encoding": "identity",
                },
                extensions={"sni_hostname": allowed_host},
            ) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                if response.status_code != 200:
                    raise SourceUnavailable(
                        "The posting source did not return a public listing.",
                        retryable=response.status_code == 429
                        or response.status_code >= 500,
                    )
                if (
                    response.headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                    != mime
                    or response.headers.get("content-encoding", "identity").lower()
                    != "identity"
                ):
                    raise SourceUnavailable("The source response type is unsupported.")
                content = bytearray()
                async for chunk in response.aiter_raw(chunk_size=65536):
                    if len(content) + len(chunk) > max_bytes:
                        raise SourceUnavailable(
                            "The source response exceeds the allowed size."
                        )
                    content.extend(chunk)
                return bytes(content), url
    raise SourceUnavailable("The source exceeded the redirect limit.")


def parse(platform: str, payload: object, ref: ResolvedInput) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise SourceUnavailable("Unexpected posting response.")
    if platform == "greenhouse":
        if str(payload.get("id")) != ref.external_job_id:
            raise SourceUnavailable(
                "The response does not match the requested posting."
            )
        location = payload.get("location")
        return {
            "title": payload.get("title"),
            "description": visible(str(payload.get("content") or "")),
            "location": location.get("name") if isinstance(location, dict) else None,
            "company": payload.get("company_name"),
            "apply_url": payload.get("absolute_url"),
        }
    if platform == "lever":
        if str(payload.get("id")) != ref.external_job_id:
            raise SourceUnavailable(
                "The response does not match the requested posting."
            )
        cats = payload.get("categories")
        cats = cats if isinstance(cats, dict) else {}
        return {
            "title": payload.get("text"),
            "description": payload.get("descriptionPlain")
            or visible(str(payload.get("description") or "")),
            "location": cats.get("allLocations") or cats.get("location"),
            "employment": cats.get("commitment"),
            "department": cats.get("department"),
            "workplace": payload.get("workplaceType"),
            "apply_url": payload.get("applyUrl"),
        }
    jobs = payload.get("jobs")
    if isinstance(jobs, list):
        for job in jobs:
            if not isinstance(job, dict) or job.get("isListed") is not True:
                continue
            link = job.get("jobUrl")
            if not isinstance(link, str) or not ref.canonical_url:
                continue
            try:
                actual = validate_url(link).split("?")[0].rstrip("/")
            except ValueError:
                continue
            if actual != ref.canonical_url.split("?")[0].removesuffix(
                "/application"
            ).rstrip("/"):
                continue
            secondary = job.get("secondaryLocations")
            locations = [job.get("location")]
            if isinstance(secondary, list):
                locations.extend(
                    item.get("address") or item.get("location")
                    for item in secondary[:24]
                    if isinstance(item, dict)
                )
            return {
                "title": job.get("title"),
                "description": job.get("descriptionPlain")
                or visible(str(job.get("descriptionHtml") or "")),
                "location": locations,
                "employment": job.get("employmentType"),
                "department": job.get("department"),
                "workplace": job.get("workplaceType"),
                "published": job.get("publishedAt"),
                "apply_url": job.get("applyUrl"),
            }
    raise SourceUnavailable("No matching listed posting was returned.")


async def retrieve(
    ref: ResolvedInput,
    *,
    timeout_seconds: float,
    max_bytes: int,
    redirects: int,
) -> PostingResponse:
    if ref.access != "public_api" or not ref.external_job_id or not ref.board_id:
        raise SourceUnavailable("This source requires supplied content.")
    board, job = ref.board_id, ref.external_job_id
    if not (ID.fullmatch(board) and ID.fullmatch(job)):
        raise SourceUnavailable("Invalid posting reference.")
    if ref.platform == "greenhouse":
        host, path = (
            "boards-api.greenhouse.io",
            f"/v1/boards/{board}/jobs/{job}?content=true",
        )
    elif ref.platform == "lever":
        host = (
            "api.eu.lever.co"
            if urlsplit(ref.canonical_url or "").hostname == "jobs.eu.lever.co"
            else "api.lever.co"
        )
        path = f"/v0/postings/{board}/{job}?mode=json"
    elif ref.platform == "ashby":
        host, path = "api.ashbyhq.com", f"/posting-api/job-board/{board}"
    else:
        raise SourceUnavailable("This source has no public adapter.")
    try:
        async with asyncio.timeout(timeout_seconds):
            if host not in API_HOSTS:
                raise SourceUnavailable("The API host is unavailable.")
            payload, url = await _body(
                f"https://{host}{path}", host, max_bytes, redirects, "application/json"
            )
            return PostingResponse(parse(ref.platform, json.loads(payload), ref), url)
    except (
        TimeoutError,
        httpx.HTTPError,
        OSError,
        ValueError,
        RecursionError,
    ) as error:
        if isinstance(error, SourceUnavailable):
            raise
        raise SourceUnavailable(
            "The approved source could not be retrieved.",
            retryable=isinstance(error, (TimeoutError, httpx.TransportError, OSError)),
        ) from None


async def retrieve_official(
    url: str, *, timeout_seconds: float, max_bytes: int, redirects: int
) -> tuple[str, str]:
    # The caller has already matched the host against the operator's exact allowlist.
    try:
        async with asyncio.timeout(timeout_seconds):
            host = urlsplit(validate_url(url)).hostname or ""
            body, observed = await _body(url, host, max_bytes, redirects, "text/html")
            return body.decode("utf-8", errors="replace"), observed
    except (TimeoutError, httpx.HTTPError, OSError, ValueError) as error:
        if isinstance(error, SourceUnavailable):
            raise
        raise SourceUnavailable(
            "The approved careers page could not be retrieved.",
            retryable=isinstance(error, (TimeoutError, httpx.TransportError, OSError)),
        ) from None
