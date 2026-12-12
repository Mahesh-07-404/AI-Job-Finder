"""Optional loopback-only Ollama embeddings."""

import json

import httpx

from sdk.core.errors import ProviderUnavailableError
from sdk.research.knowledge import DIMENSIONS, vector_literal


class OllamaEmbeddings:
    def __init__(self, model: str, timeout: int) -> None:
        self.name, self.timeout = model, timeout
        self.model = f"ollama:{model}:384:v1"

    async def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        if not 0 < len(texts) <= 16 or any(
            not item or len(item) > 8000 for item in texts
        ):
            raise ValueError("Embedding batch exceeds supported limits.")
        try:
            async with httpx.AsyncClient(
                trust_env=False, timeout=self.timeout
            ) as client:
                async with client.stream(
                    "POST",
                    "http://127.0.0.1:11434/api/embed",
                    follow_redirects=False,
                    json={
                        "model": self.name,
                        "input": texts,
                        "truncate": False,
                        "dimensions": DIMENSIONS,
                    },
                ) as response:
                    response.raise_for_status()
                    content = bytearray()
                    async for block in response.aiter_bytes(chunk_size=16_384):
                        if len(content) + len(block) > 500_000:
                            raise ValueError
                        content.extend(block)
            batch = json.loads(content)["embeddings"]
            if not isinstance(batch, list) or len(batch) != len(texts):
                raise ValueError
            vectors = tuple(tuple(float(v) for v in row) for row in batch)
            for vector in vectors:
                vector_literal(vector)
            return vectors
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise ProviderUnavailableError() from None
