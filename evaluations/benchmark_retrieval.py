"""Measure lexical and vector ranking on synthetic, owner-scoped fixtures."""

import asyncio
import json
import os
from datetime import UTC, datetime
from statistics import median, quantiles
from time import perf_counter
from uuid import uuid4

from apps.config import load_settings
from database.connection import Database, database_loop
from database.knowledge import replace_chunks, retrieve_chunks
from sdk.research.knowledge import DIMENSIONS, Chunk
from sdk.storage.models import DocumentAsset


async def run(port: int) -> None:
    settings = load_settings(
        env_file=None,
        environ={
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": (
                "postgresql://m04_fixture:m04-runtime-fixture"
                f"@127.0.0.1:{port}/postgres"
            ),
        },
    )
    db = Database(settings)
    model = "synthetic-release-retrieval"
    digest = "a" * 64
    target = (1.0, 0.0) + (0.0,) * (DIMENSIONS - 2)
    other = (0.0, 1.0) + (0.0,) * (DIMENSIONS - 2)
    try:
        owners = (uuid4(), uuid4())
        expected = {}
        for owner in owners:
            document_id = uuid4()
            chunks = tuple(
                Chunk(
                    id=uuid4(),
                    document_id=document_id,
                    document_hash=digest,
                    locator=f"fixture:{index}",
                    text="orchid calibration" if index == 0 else "routine inventory",
                    tokens=2,
                )
                for index in range(128)
            )
            expected[owner] = chunks[0].id
            async with db.unit_of_work() as work:
                await work.documents.create(
                    DocumentAsset(
                        id=document_id,
                        owner_id=owner,
                        object_key=str(document_id),
                        bucket="fixture",
                        media_type="text/plain",
                        size_bytes=1,
                        content_hash=digest,
                        created_at=datetime.now(UTC),
                    )
                )
                await work.commit()
            async with db.workflow_transaction() as repo:
                await replace_chunks(
                    repo,
                    owner,
                    document_id,
                    model,
                    chunks,
                    (target,) + (other,) * 127,
                    256,
                )
        results = {}
        for mode, vector in (("lexical", None), ("vector", target)):
            timings = []
            for trial in range(41):
                owner = owners[trial % 2]
                start = perf_counter()
                async with db.workflow_transaction() as repo:
                    chunks = await retrieve_chunks(
                        repo, owner, model, "orchid calibration", vector, 5
                    )
                elapsed = (perf_counter() - start) * 1000
                if tuple(chunk.id for chunk in chunks) != (expected[owner],):
                    raise RuntimeError(f"{mode} relevance or owner isolation failed.")
                if trial:
                    timings.append(elapsed)
            results[mode] = {
                "queries": len(timings),
                "recall_at_5": 1.0,
                "foreign_results": 0,
                "p50_ms": round(median(timings), 2),
                "p95_ms": round(quantiles(timings, n=20)[18], 2),
            }
        print(json.dumps({"chunks": 256, "modes": results}, indent=2), flush=True)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(run(int(os.environ["M04_TEST_PORT"])), loop_factory=database_loop)
