"""Expected outcomes for SDK operations."""

from typing import Annotated, Literal

from pydantic import Field

from sdk.core.enums import Outcome
from sdk.core.errors import ErrorDetail
from sdk.core.models.base import DomainModel
from sdk.core.validation import Text


class Success[T](DomainModel):
    status: Literal[Outcome.SUCCESS] = Outcome.SUCCESS
    data: T


class Partial[T](DomainModel):
    status: Literal[Outcome.PARTIAL] = Outcome.PARTIAL
    data: T
    limitations: Annotated[tuple[Text, ...], Field(min_length=1)]


class NotFound(DomainModel):
    status: Literal[Outcome.NOT_FOUND] = Outcome.NOT_FOUND
    reason: Text


class Failure(DomainModel):
    status: Literal[Outcome.FAILURE] = Outcome.FAILURE
    error: ErrorDetail


type Result[T] = Annotated[
    Success[T] | Partial[T] | NotFound | Failure, Field(discriminator="status")
]
