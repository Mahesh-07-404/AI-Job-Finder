# Job intelligence architecture

```mermaid
sequenceDiagram
    participant C as API or CLI
    participant P as Supabase PostgreSQL
    participant W as asyncio worker
    participant S as Approved posting source
    C->>P: Store input, workflow, and opaque ticket
    W->>P: Claim ticket and reserve budget
    opt Enabled permitted source
        W->>S: Bounded GET on a validated pinned destination
        S-->>W: Posting data or safe failure
    end
    W->>W: Extract, normalize, and evaluate evidence
    W->>P: Commit fenced result, evidence, and version
    C->>P: Read progress or report
```

The SDK resolves inputs without network access. Approved providers retrieve data with host, redirect, time, concurrency and response limits. The engine records extraction origins and produces a typed report. The workflow aggregate holds the report, while immutable evidence and versioned vacancies use M04 repositories. A failed persistence write rolls back the workflow completion in the same transaction.
