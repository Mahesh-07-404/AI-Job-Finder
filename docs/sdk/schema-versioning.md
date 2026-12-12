# Schema versioning

| Surface | Initial version | Version boundary |
| --- | --- | --- |
| SDK package | 0.1.0 | Public Python imports, symbols and behavior |
| Domain models and reports | 1.0 | schema_version field, enums, invariants and canonical field names |
| Provider ports | 1.0 | ProviderMetadata.contract_version and method signatures |
| Events | 1 | event_version and discriminator/payload schemas |

This release accepts omitted version fields as initial-version input and emits explicit versions by default. Strict readers reject unknown fields. A reader upgrade may add an optional field with a default and continue accepting old payloads. Emitting that field to old strict readers requires a compatible projection or a negotiated reader upgrade. New enum values also need a reader upgrade. Renaming or deleting fields, tightening accepted data or changing semantics requires a versioned migration or explicit adapter. Keep deprecation and transition notes with relevant release changes.

The canonical report field is recruitment_routes. Export JSON Schema using HiringIntelligenceReport.model_json_schema() or TypeAdapter(DomainEvent).json_schema(). Contract tests pin initial discriminator values and verify representative JSON round trips.
