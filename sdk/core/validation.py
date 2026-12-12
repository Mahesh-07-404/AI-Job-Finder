"""Offline structural validation shared by domain contracts."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, Field, HttpUrl, StringConstraints

type Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
type Count = Annotated[int, Field(ge=0, strict=True)]
type PositiveCount = Annotated[int, Field(gt=0, strict=True)]
type Amount = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
type Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
type ContentHash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


def _public_url(value: HttpUrl) -> HttpUrl:
    if value.username is not None or value.password is not None:
        raise ValueError("URL must omit user credentials.")
    return value


def _email(value: str) -> str:
    local, _, domain = value.rpartition("@")
    valid_local = re.fullmatch(r"[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~.-]+", local)
    labels = domain.split(".")
    valid_domain = len(labels) >= 2 and all(
        re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
        for label in labels
    )
    if (
        not valid_local
        or not valid_domain
        or len(local) > 64
        or len(value) > 254
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
    ):
        raise ValueError("Expected a structurally valid email address.")
    return f"{local}@{domain.lower()}"


type UtcTimestamp = Annotated[AwareDatetime, AfterValidator(_utc)]
type SourceUrl = Annotated[HttpUrl, AfterValidator(_public_url)]
type EmailAddress = Annotated[Text, AfterValidator(_email)]
