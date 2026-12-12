# Retrieval benchmarks

Run `uv run hiring-intelligence knowledge benchmark`. The packaged [fictional dataset](../../../sdk/research/retrieval_fixture.json) contains five short documents, five exact topical queries and one unrelated query. The observed offline run found the expected document at rank one for all five queries in each of lexical, hash-vector and hybrid modes. Each abstained for the negative query. One measured run took 8.07 ms. This checks wiring and deterministic abstention. It does not estimate semantic quality or hosted database performance.

The disposable PostgreSQL integration also exercises actual FTS, pgvector cosine retrieval, rank fusion, owner isolation, index reuse, reindexing and asset deletion. A multilingual, natural-language and large-corpus quality evaluation remains open.
