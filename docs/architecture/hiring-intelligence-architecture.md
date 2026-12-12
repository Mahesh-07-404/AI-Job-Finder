# Hiring intelligence architecture

```mermaid
flowchart LR
  A[Normalized job] --> B[Classification]
  A --> C[Company profile from scoped evidence]
  C --> D[Published URL routes]
  D --> E[Employer, vacancy and evidence checks]
  E --> F[Independent relevance report]
  B --> G[Optional private knowledge citations]
  F --> H[Fenced PostgreSQL result]
  G --> H
```

The local API submits seven bounded objectives including the combined hiring report. Current first-party observations can establish a company profile or recruitment responsibility. Private knowledge can provide candidate context and citations without substantiating an external claim. The milestone does not discover people or generate contact addresses.
