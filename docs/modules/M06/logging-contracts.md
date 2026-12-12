# Logging contract

Operational records carry UTC time, level, service/version, environment, component and stable event. Context supplies request, correlation, trace, workflow, task and attempt identifiers. Library logs omit raw message and traceback text. Typed errors use safe codes. Do not pass payloads, SQL, credentials or private data to telemetry.
