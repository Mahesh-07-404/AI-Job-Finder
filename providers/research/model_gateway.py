"""Structured generation for the synthetic diagnostic."""

import asyncio
import json
from ipaddress import ip_address
from uuid import UUID

import httpx
from pydantic import ValidationError

from apps.config_sections import AISettings
from sdk.core.models.base import DomainModel
from sdk.core.models.research import ResearchUsage
from sdk.research.diagnostic import FIXTURE, Proposal


def local_model_enabled(settings: AISettings) -> bool:
    if not (settings.enabled and settings.provider == "ollama" and settings.model):
        return False
    host = settings.ollama_base_url.host or ""
    try:
        return ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


class ModelGateway:
    def __init__(
        self, client: httpx.AsyncClient | None = None, model: str = ""
    ) -> None:
        self.client, self.model = client, model
        self.observed_usage: ResearchUsage | None = None

    async def proposal(
        self, read: bool, subject: UUID = FIXTURE, max_tokens: int = 128
    ) -> Proposal | None:
        self.observed_usage = None
        if subject != FIXTURE:
            return None
        if self.client is None:
            return Proposal(tool="finish" if read else "read_fixture", resource=FIXTURE)
        message = f"Synthetic fixture {FIXTURE}. " + (
            "Fixture read: synthetic vacancy title, Example Engineer. Return finish."
            if read
            else "Request read_fixture."
        )
        return await self.structured(Proposal, message, max_tokens=max_tokens)

    async def structured[T: DomainModel](
        self,
        schema: type[T],
        message: str,
        *,
        max_tokens: int = 128,
    ) -> T | None:
        self.observed_usage = None
        if self.client is None or not 1 <= max_tokens <= 128 or len(message) > 512:
            return None
        try:
            async with (
                asyncio.timeout(8),
                self.client.stream(
                    "POST",
                    "/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "format": schema.model_json_schema(),
                        "options": {
                            "num_predict": min(128, max_tokens),
                            "num_ctx": 1024,
                            "temperature": 0,
                        },
                        "messages": [{"role": "user", "content": message}],
                    },
                    follow_redirects=False,
                ) as response,
            ):
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    if len(body) + len(chunk) > 32_768:
                        return None
                    body.extend(chunk)
            data = json.loads(body)
            if data.get("done") is not True:
                return None
            observed = ResearchUsage(
                requests_consumed=1,
                input_tokens=data["prompt_eval_count"],
                output_tokens=data["eval_count"],
            )
            if (observed.output_tokens or 0) > min(128, max_tokens) or (
                observed.input_tokens or 0
            ) > 896:
                return None
            self.observed_usage = observed
            return schema.model_validate_json(data["message"]["content"])
        except (
            TimeoutError,
            httpx.HTTPError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            ValidationError,
        ):
            return None
