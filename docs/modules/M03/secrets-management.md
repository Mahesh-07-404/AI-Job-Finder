# Secrets management

See [secret handling](../../security/secret-handling-policy.md) for storage, ownership and redaction. M03 provides environment-backed loading and protected wrappers. It does not expose a public inspection route. The existing developer dotenv is read in place and is never rewritten. `config doctor` reports whether values are present and distinguishes that from connectivity.
