import asyncio
from uuid import uuid4

from sdk.research.content import TextSection
from sdk.research.knowledge import (
    LocalHashEmbedding,
    assemble,
    make_chunks,
    vector_literal,
)


def test_chunk_identity_budget_and_embedding() -> None:
    doc = uuid4()
    sections = (TextSection(locator="pdf:page:1", text="security operations " * 50),)
    chunks = make_chunks(doc, "a" * 64, sections, size=20, overlap=2)
    assert chunks == make_chunks(doc, "a" * 64, sections, size=20, overlap=2)
    assert all(
        item.tokens <= 20 and item.locator.startswith("pdf:page:1") for item in chunks
    )
    assert assemble(chunks, chunks, top_k=2, max_tokens=40) == chunks[:2]
    vectors = asyncio.run(
        LocalHashEmbedding().embed(("security operations", "security operations"))
    )
    assert vectors[0] == vectors[1]
    assert vector_literal(vectors[0]).startswith("[")
