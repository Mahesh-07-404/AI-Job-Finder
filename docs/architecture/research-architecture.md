# Research architecture

```mermaid
sequenceDiagram
    participant A as Local API or CLI
    participant P as Supabase PostgreSQL
    participant W as asyncio worker
    participant S as Authorized source or private Storage
    A->>P: Submit typed objective and internal ID
    W->>P: Lease ticket and reserve budget
    opt Authorized external access
        W->>S: Bounded retrieval
        S-->>W: Untrusted data
    end
    W->>W: Classify, parse or assess
    W->>P: Commit fenced result and observations
    A->>P: Read progress or result
```

Composition lives in `engines/research/service.py`. The worker can execute four typed objectives. A company search proposes candidate sources and may retrieve one approved first-party page. Document bytes enter through private Storage. Claim assessment consumes already registered observations. The queue carries opaque identifiers and supports cancellation, retries and deadlines under the existing workflow controls.
