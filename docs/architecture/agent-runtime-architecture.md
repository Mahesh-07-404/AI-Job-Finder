# Diagnostic agent architecture

```mermaid
flowchart LR
    API --> PostgreSQL
    PostgreSQL --> Worker
    Worker --> Diagnostic
    Diagnostic --> Proposal
    Proposal --> ScopeCheck
    ScopeCheck --> Worker
```

The registered read step commits its typed checkpoint to PostgreSQL. The dependent finish step loads that result under the same owned workflow and emits the final citation.
