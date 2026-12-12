# Document processing architecture

```mermaid
flowchart LR
    A[Authenticated stream] --> B[Private Supabase Storage]
    B --> C[Owner-scoped asset reference]
    C --> D[Queue worker verifies hash]
    D --> E[Timed parser subprocess]
    E --> F[Report locators and content hash]
```

Input limits apply before upload and before parsing. An upload and database metadata write cross a storage boundary. The configured bucket must be private. The worker rechecks document ownership, bytes and hash before handing input to a fixed subprocess. Parsed text is available in the SDK; the workflow retains metadata and locators to minimize private data duplication.
