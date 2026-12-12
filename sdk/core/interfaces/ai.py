"""Typed model and embedding ports without vendor payloads."""

from typing import Annotated, Protocol

from pydantic import Field, FiniteFloat

from sdk.core.context import ExecutionContext
from sdk.core.interfaces.providers import Provider
from sdk.core.models.base import DomainModel
from sdk.core.models.research import ResearchUsage
from sdk.core.results import Result
from sdk.core.validation import PositiveCount, Text


class ModelRequest(DomainModel):
    task: Text
    instructions: Text
    input_text: Text = Field(repr=False)
    max_output_tokens: PositiveCount


class ModelResponse[T: DomainModel](DomainModel):
    output: T
    model_id: Text
    usage: ResearchUsage


class EmbeddingRequest(DomainModel):
    text: Text = Field(repr=False)


class EmbeddingResponse(DomainModel):
    model_id: Text
    vector: Annotated[tuple[FiniteFloat, ...], Field(min_length=1)]
    usage: ResearchUsage


class LanguageModelProvider(Provider, Protocol):
    """Validate against the caller's concrete response schema and preserve usage."""

    async def generate_structured[T: DomainModel](
        self,
        request: ModelRequest,
        response_type: type[ModelResponse[T]],
        context: ExecutionContext,
    ) -> Result[ModelResponse[T]]: ...


class EmbeddingProvider(Provider, Protocol):
    """Return a finite vector with provider-observed usage."""

    async def embed(
        self,
        request: EmbeddingRequest,
        context: ExecutionContext,
    ) -> Result[EmbeddingResponse]: ...
