# Career intelligence architecture

```mermaid
flowchart LR
    API --> Profiles
    API --> Queue
    Scheduler --> Queue
    Queue --> Worker
    Worker --> ApprovedBoard
    Worker --> OwnedDocuments
    Worker --> Artifacts
    Worker --> Alerts
```

Profiles, artifacts and alerts are owner scoped. A profile deletion cascades to its artifacts and alerts. Uploaded files retain their independent document lifecycle.
