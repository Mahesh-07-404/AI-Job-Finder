# Hiring graph architecture

```mermaid
erDiagram
    WORKFLOW_RUN ||--o| RECRUITMENT_GRAPH_SNAPSHOT : produces
    JOB ||--o{ RECRUITMENT_GRAPH_SNAPSHOT : scopes
    RECRUITMENT_GRAPH_SNAPSHOT ||--o{ NODE : contains
    NODE ||--o{ EDGE : endpoint
    EDGE ||--o{ EDGE_EVIDENCE : cites
    EVIDENCE_RECORD ||--o{ EDGE_EVIDENCE : supports_or_opposes
```

A snapshot carries revision and owner. Graph construction starts at a vacancy, binds the confirmed employer and includes eligible recruitment routes. Unresolved links and contradicted routes remain visible in the full snapshot. Traversal follows supported edges only and has explicit depth and node limits. Supported departments, parent or subsidiary links, and authorized agency associations can enrich the graph. Unresolved role classification is kept separate. Business-unit and broader organizational graph shapes remain open.
