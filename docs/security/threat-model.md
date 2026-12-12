# Threat model

Assets include configuration, future candidate data, source evidence and contact reports. Trust boundaries include browser to API, app to data services, future workers to external providers, and retrieved content to model tools.

| Threat | M01 control | Future gate |
| --- | --- | --- |
| Unintended access | Loopback listeners and private backing services | Authentication, TLS and tenant isolation |
| Secret leakage | Masked DSNs, sanitized errors, ignored dotenv and scan in CI | Rotation, audit and redacted telemetry |
| SSRF | No user URL fetching | Validate schemes, redirects and resolved IPs at each hop, enforce egress rules |
| Prompt injection | No model access | Treat sources as data, use allowlisted tools and validated outputs, isolate credentials |
| Hostile documents | No uploads or parser | Isolated parser with resource, file size and type limits |
| Unauthorized collection | No research adapters | Permission registry, explicit budgets and retention/deletion |
| False contact claims | No contact endpoints | Evidence eligibility, conflict and abstention tests |
| Communication abuse | Draft-only architecture | Protect draft export and prevent transport dependencies |
| Supply-chain compromise | Lockfiles and secret scan | Advisory/license review, provenance and image updates |
