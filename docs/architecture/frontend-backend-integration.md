# Frontend and backend integration

```mermaid
sequenceDiagram
    Browser->>API: Verify signed-in owner
    Browser->>API: Submit typed objective
    API->>PostgreSQL: Queue durable run
    Worker->>PostgreSQL: Complete run with evidence
    Browser->>API: Read run progress and owned result
```

The browser keeps its configured API origin separate from untrusted vacancy or evidence destinations.
