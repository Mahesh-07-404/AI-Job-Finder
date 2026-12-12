# Company resolution architecture

```mermaid
flowchart LR
    A[Observed organization name] --> B[Exact-name candidates]
    A --> C[Permitted first-party vacancy evidence]
    B --> D[Resolution decision]
    C --> D
    D --> E[Confirmed employer or explicit uncertainty]
    E --> F[Evidence and company persistence]
```

The system checks exact vacancy scope and the first-party source chain before confirmation. The runtime can confirm a posting on a configured official host when its structured organization website agrees with that host. It derives a careers route only from an explicit, permitted link. Other adapters can supply trusted employer observations to the SDK. A board URL, similarly named company or agency listing alone leaves employer identity unresolved. See [domain evidence policy](../modules/M10/domain-evidence-policy.md).
