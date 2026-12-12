# Recruitment contact architecture

```mermaid
sequenceDiagram
    participant A as Operator
    participant P as PostgreSQL queue
    participant W as asyncio worker
    participant S as Approved first-party source
    A->>P: Submit ordered recruitment objective
    W->>P: Claim and reserve source budget
    opt Approved and explicitly enabled discovery
        W->>S: Bounded pinned HTTPS read
        S-->>W: Untrusted posting HTML
    end
    W->>W: Validate publication, ownership and relevance
    W->>P: Commit evidence, routes, assessments and graph
    A->>P: Read progress and current supported routes
```

Controlled providers produce observations. The gateway validates employer, vacancy, URL, source permission, locator, checksum and normalized organizational mailbox scope. Ownership confirms an observed publication under current organizational evidence. Deliverability stays unchecked.
