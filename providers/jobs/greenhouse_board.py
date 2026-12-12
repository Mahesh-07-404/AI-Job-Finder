"""Fetch one configured Greenhouse board using the bounded ATS transport."""

import asyncio
import json
from datetime import UTC, datetime
from urllib.parse import urlsplit

from pydantic import HttpUrl, ValidationError

from providers.jobs.public_ats import SourceUnavailable, _body
from sdk.core.models.jobs import JobInput, JobPosting
from sdk.jobs.extraction import Extraction
from sdk.jobs.normalization import normalize as normalize_job
from sdk.jobs.resolver import ID, resolve
from sdk.jobs.source_sync import ListingBatch

HOST = "boards-api.greenhouse.io"


def board_endpoint(board: str) -> str:
    if not ID.fullmatch(board):
        raise SourceUnavailable("Invalid board scope.")
    return f"https://{HOST}/v1/boards/{board}/jobs"


def normalize(payload: object, board: str, limit: int, now: datetime) -> ListingBatch:
    if not isinstance(payload, dict) or not isinstance(
        rows := payload.get("jobs"), list
    ):
        raise SourceUnavailable("Unexpected board listing response.")
    listings: dict[str, JobPosting] = {}
    for row in rows[:limit]:
        if not isinstance(row, dict) or row.get("internal_job_id") is None:
            continue
        identifier = str(row.get("id", ""))
        title = row.get("title")
        if (
            not identifier.isascii()
            or not identifier.isdecimal()
            or len(identifier) > 30
        ):
            continue
        if not isinstance(title, str) or not title.strip() or len(title) > 512:
            continue
        try:
            url = HttpUrl(row.get("absolute_url", ""))
            if url.scheme != "https" or url.host not in {
                "boards.greenhouse.io",
                "job-boards.greenhouse.io",
            }:
                continue
            ref = resolve(JobInput(url=url))
        except (ValidationError, ValueError, TypeError):
            continue
        if ref.board_id != board or ref.external_job_id != identifier:
            continue
        canonical = HttpUrl(str(url).split("?")[0].split("#")[0].rstrip("/"))
        location = row.get("location")
        name = location.get("name") if isinstance(location, dict) else None
        posting = normalize_job(
            ref.model_copy(update={"canonical_url": str(canonical)}),
            Extraction(
                fields={"title": title, "location": name},
                locators={"title": f"greenhouse:jobs:{identifier}:title"},
                source_url=board_endpoint(board),
                observed_at=now,
                origin="posting_api",
                outcome="partial",
            ),
        )
        if posting is not None:
            listings.setdefault(identifier, posting)
    return ListingBatch(
        listings=tuple(listings.values()),
        observed=len(rows),
        omitted=len(rows) - len(listings),
    )


class GreenhouseBoard:
    def __init__(self, timeout: int, max_bytes: int) -> None:
        self.timeout, self.max_bytes = timeout, max_bytes

    async def retrieve(self, board: str, limit: int) -> ListingBatch:
        if not ID.fullmatch(board) or not 1 <= limit <= 100:
            raise SourceUnavailable("Invalid board scope or limit.")
        endpoint = board_endpoint(board)
        async with asyncio.timeout(self.timeout):
            body, final = await _body(
                endpoint, HOST, self.max_bytes, 0, "application/json"
            )
        if urlsplit(final).path != urlsplit(endpoint).path:
            raise SourceUnavailable("Unexpected board endpoint.")
        try:
            return normalize(json.loads(body), board, limit, datetime.now(UTC))
        except (UnicodeError, json.JSONDecodeError):
            raise SourceUnavailable("Invalid board response.") from None
