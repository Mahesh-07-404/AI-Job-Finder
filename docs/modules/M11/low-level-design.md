# Department and role classification design

The versioned taxonomy and deterministic aliases live in `sdk/jobs/classification.py`. Explicit department values take precedence, followed by role-title and responsibility signals. Multiple departments preserve alternatives and uncertainty. Known titles and source grades do not imply responsibility for people.

See [research architecture](../../architecture/research-architecture.md) and [ADR-027](../../adr/027-bounded-research-objectives.md).
