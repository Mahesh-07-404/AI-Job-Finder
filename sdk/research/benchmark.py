"""Small deterministic smoke benchmark with a fictional corpus."""

import json
import re
from importlib.resources import files
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from sdk.research.knowledge import Chunk, LocalHashEmbedding, assemble


async def benchmark() -> dict[str, object]:
    started = perf_counter()
    fixture = json.loads(
        files("sdk.research").joinpath("retrieval_fixture.json").read_text()
    )
    corpus = tuple(
        Chunk(
            id=uuid5(NAMESPACE_URL, f"benchmark:{item['id']}"),
            document_id=uuid5(NAMESPACE_URL, f"document:{item['id']}"),
            document_hash="a" * 64,
            locator=item["id"],
            text=item["text"],
            tokens=len(item["text"].split()),
        )
        for item in fixture["documents"]
    )
    model = LocalHashEmbedding()
    embedded = await model.embed(tuple(item.text for item in corpus))
    counters = {mode: 0 for mode in ("lexical", "vector", "hybrid")}
    empty_correct = dict(counters)
    positives = negatives = 0
    for case in fixture["queries"]:
        query, expected = case["query"], case["expected"]
        terms = set(re.findall(r"\w+", query.casefold()))
        lexical = tuple(
            item
            for item in corpus
            if terms <= set(re.findall(r"\w+", item.text.casefold()))
        )
        vector = (await model.embed((query,)))[0]
        similarities = [
            sum(a * b for a, b in zip(vector, candidate, strict=True))
            for candidate in embedded
        ]
        order = sorted(
            range(len(corpus)), key=lambda i: (-similarities[i], str(corpus[i].id))
        )
        semantic = tuple(corpus[i] for i in order if similarities[i] >= 0.25)
        hybrid = assemble(lexical, semantic, top_k=3, max_tokens=100)
        if expected is None:
            negatives += 1
        else:
            positives += 1
        for mode, results in (
            ("lexical", lexical),
            ("vector", semantic),
            ("hybrid", hybrid),
        ):
            if expected is None:
                empty_correct[mode] += not results
            else:
                counters[mode] += bool(results and results[0].locator == expected)
    return {
        "corpus": len(corpus),
        "positive_queries": positives,
        "negative_queries": negatives,
        "top_one_hits": counters,
        "negative_abstentions": empty_correct,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2),
        "embedding_model": model.model,
    }
