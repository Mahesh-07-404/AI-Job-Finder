# ADR-028 Evidence-gated hiring intelligence

Use the existing bounded research workflow and topic-specific SDKs. Human review can activate a canonical association while both entity records and the evidence remain intact. A reversal makes that association inactive through an append-only event.

Keep private knowledge in PostgreSQL. A pgvector migration adds owner-filtered chunks, model keys, lexical FTS and cosine HNSW. The backend binds the owner transaction-locally and verifies the private Storage asset before indexing. Chunk text and embeddings are removed from the workflow result after publishing the index.

Assess only already published recruitment URL routes that meet employer, exact evidence and freshness requirements. Score each eligible route independently. Communication remains draft-only. Entity graph and cross-route ranking remain assigned to M21 and M22.
