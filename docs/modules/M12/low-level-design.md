# Search provider SDK design

`SearchGateway` executes bounded provider-independent requests, normalizes candidate URLs and limits query count and accepted sources. Brave and Tavily use fixed endpoints. Search responses serve only as discovery.

See [research architecture](../../architecture/research-architecture.md) and [ADR-027](../../adr/027-bounded-research-objectives.md).
