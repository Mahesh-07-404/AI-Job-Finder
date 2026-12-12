# Knowledge retrieval architecture

```mermaid
sequenceDiagram
  participant A as Operator
  participant Q as PostgreSQL workflow
  participant S as Private Storage
  participant W as Worker
  participant K as pgvector and FTS
  A->>Q: Queue document ID
  W->>S: Verify owner, bytes and source hash
  W->>W: Parse, segment and embed bounded text
  W->>K: Publish inside the lease fence
  A->>K: Owner-scoped lexical, vector or hybrid lookup
  K-->>A: Bounded cited chunks
```

The default 384-dimensional lexical hash vector is deterministic and credential-free. The optional loopback Ollama embedder targets local all-minilm. Full-text and cosine paths can run independently and hybrid retrieval combines ranks. Retrieved text is inert data and cannot change configuration or workflow budgets. Generation, reranking models and agent calls are deferred.
