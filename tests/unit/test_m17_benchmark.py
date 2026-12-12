import asyncio

from sdk.research.benchmark import benchmark


def test_fictional_retrieval_benchmark() -> None:
    result = asyncio.run(benchmark())
    assert result["top_one_hits"] == {"lexical": 5, "vector": 5, "hybrid": 5}
    assert result["negative_abstentions"] == {"lexical": 1, "vector": 1, "hybrid": 1}
