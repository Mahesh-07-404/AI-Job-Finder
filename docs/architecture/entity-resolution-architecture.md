# Entity resolution architecture

```mermaid
flowchart LR
  A[Stored entity] --> B[Bounded candidate query]
  B --> C[Typed identity and evidence checks]
  C --> D[Persisted resolution result]
  D --> E[Operator review]
  E --> F[Append-only decision and reversal history]
```

Company candidates use normalized names and reported domains. Job candidates use existing repository projections. Same name and similar job titles generate review candidates. Conflicting company domains and parent-relationship edges prevent promotion. Confirmation requires scoped official bindings and explicit review. Existing records keep their IDs.
