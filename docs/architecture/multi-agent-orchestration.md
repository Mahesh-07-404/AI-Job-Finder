# Multi-agent orchestration

```mermaid
sequenceDiagram
    Operator->>Queue: Submit job ID
    Planner->>PostgreSQL: Persist approved plan
    Collector->>PostgreSQL: Persist candidate route references
    Reviewer->>PostgreSQL: Persist evidence review
    Reporter->>PostgreSQL: Publish M28 report
```

Existing workflow states cover queued, running, cancelled and terminal results. Lease fencing protects each checkpoint.
