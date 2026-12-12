"""Stable private chunks, provider-independent vectors and ranked context."""

import re
from collections.abc import Sequence
from hashlib import sha256
from math import isfinite, sqrt
from typing import Protocol
from uuid import NAMESPACE_URL, UUID, uuid5

from sdk.core.models.base import DomainModel
from sdk.research.content import TextSection, redact_addresses

DIMENSIONS = 384
TOKENS = re.compile(r"\w+|[^\w\s]", re.UNICODE)


class Chunk(DomainModel):
    id: UUID
    document_id: UUID
    document_hash: str
    locator: str
    text: str
    tokens: int


class IndexBatch(DomainModel):
    model: str
    chunks: tuple[Chunk, ...]
    vectors: tuple[tuple[float, ...], ...]


class Embeddings(Protocol):
    model: str

    async def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class LocalHashEmbedding:
    """Portable lexical-vector baseline for offline evaluation."""

    model = "hash-384-v1"

    async def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        vectors = []
        for text in texts:
            vector = [0.0] * DIMENSIONS
            for token in re.findall(r"\w+", text.casefold())[:4000]:
                digest = sha256(token.encode()).digest()
                vector[int.from_bytes(digest[:4]) % DIMENSIONS] += (
                    1 if digest[4] & 1 else -1
                )
            norm = sqrt(sum(value * value for value in vector))
            if not norm:
                vector[0] = 1.0
                norm = 1.0
            vectors.append(tuple(value / norm for value in vector))
        return tuple(vectors)


def make_chunks(
    document: UUID,
    digest: str,
    sections: tuple[TextSection, ...],
    *,
    size: int = 180,
    overlap: int = 24,
    maximum: int = 100,
) -> tuple[Chunk, ...]:
    if not 1 <= size <= 512 or not 0 <= overlap < size or not 1 <= maximum <= 200:
        raise ValueError("Invalid chunk limits.")
    chunks = []
    for section in sections:
        body = redact_addresses(section.text)
        tokens = tuple(TOKENS.finditer(body))
        for start in range(0, len(tokens), size - overlap):
            end = min(start + size, len(tokens))
            text = body[tokens[start].start() : tokens[end - 1].end()]
            locator = f"{section.locator}:token:{start}"
            key = f"{document}:{digest}:{size}:{overlap}:{locator}"
            chunks.append(
                Chunk(
                    id=uuid5(NAMESPACE_URL, key),
                    document_id=document,
                    document_hash=digest,
                    locator=locator,
                    text=text,
                    tokens=end - start,
                )
            )
            if len(chunks) == maximum:
                return tuple(chunks)
            if end == len(tokens):
                break
    return tuple(chunks)


def vector_literal(vector: Sequence[float]) -> str:
    if len(vector) != DIMENSIONS or not all(
        isfinite(v) and abs(v) <= 1e6 for v in vector
    ):
        raise ValueError("Invalid embedding vector.")
    if not any(vector):
        raise ValueError("Embedding vectors must be nonzero.")
    return "[" + ",".join(format(v, ".8g") for v in vector) + "]"


def assemble(
    lexical: tuple[Chunk, ...],
    vector: tuple[Chunk, ...],
    *,
    top_k: int,
    max_tokens: int,
) -> tuple[Chunk, ...]:
    ranks: dict[UUID, float] = {}
    candidates: dict[UUID, Chunk] = {}
    for ranking in (lexical, vector):
        seen: set[UUID] = set()
        for rank, chunk in enumerate(ranking, 1):
            if chunk.id in seen:
                continue
            seen.add(chunk.id)
            candidates[chunk.id] = chunk
            ranks[chunk.id] = ranks.get(chunk.id, 0.0) + 1 / (60 + rank)
    result = []
    used = 0
    for identifier in sorted(ranks, key=lambda key: (-ranks[key], str(key))):
        chunk = candidates[identifier]
        if used + chunk.tokens <= max_tokens:
            result.append(chunk)
            used += chunk.tokens
        if len(result) >= top_k:
            break
    return tuple(result)
