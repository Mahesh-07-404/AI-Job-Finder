# Core SDK

Import domain models, outcomes, context and version constants from `sdk.core`. Use `sdk.core.enums` for all domain enums, `sdk.core.interfaces` for provider and repository ports, `sdk.core.events` for concrete event types, `sdk.core.errors` for typed exceptions and `sdk.core.policies` for policy ports and decisions.

The SDK is part of the existing Python distribution and depends on the standard library and Pydantic. DTOs are frozen, forbid undeclared fields and revalidate nested model instances. Public wire models support model_validate_json, model_dump_json and model_json_schema. Use TypeAdapter for a union, such as DomainEvent or JobExtractionResult.

Runtime services own network permissions, source checks, validation providers, credential handling and persistence. An EvidenceReference is a structural pointer. Assessors must resolve it and verify the underlying record before asserting a fact. SourceUrl validates syntax without making network requests. URL retrieval still requires network-level SSRF controls.

Read the [usage examples](usage-examples.md), [error conventions](error-handling.md) and [versioning policy](schema-versioning.md).
