# ADR-018 Protected configuration and safe diagnostics

Accepted. Use environment-backed secrets, protected wrappers and structured recursive redaction. Keep explicit reveals at the integration boundary. Use fixed guidance and known fields for errors. An external secrets manager can follow the provider contract when needed. Wrappers and redaction reduce accidental disclosure and do not encrypt the process or the operator's dotenv file.
