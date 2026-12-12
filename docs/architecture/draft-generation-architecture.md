# Draft generation

```mermaid
sequenceDiagram
    Operator->>Worker: Queue profile and vacancy IDs
    Worker->>PostgreSQL: Load confirmed profile and stored job
    Worker->>Worker: Render grounded template
    Worker->>PostgreSQL: Persist private draft artifact
```

The fenced commit checks that the profile has not changed while the draft was being generated.
