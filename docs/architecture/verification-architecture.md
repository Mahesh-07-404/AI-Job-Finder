# Verification architecture

```mermaid
sequenceDiagram
    Operator->>Worker: Queue stored route ID
    Worker->>PostgreSQL: Load route and current publication
    Worker->>DNS: Resolve mail routing when allowed
    Worker->>Mailbox provider: Check eligible mailbox when opted in
    Worker->>PostgreSQL: Append observation and finish workflow
```

The policy compares source freshness, ownership and technical observations independently.
