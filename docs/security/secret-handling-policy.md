# Secret handling policy

Keep `.env` and local secret files outside version control. Commit only placeholders in `.env.example`. Database URLs and backend provider keys use SecretStr. The wrapper masks normal representations and serialization. Memory and local files still contain plaintext. Restrict file access and keep credentials out of frontend builds, model inputs, reports and logs.

The environment provider implements the small SecretsProvider contract. Managed secret managers may implement it later. Explicit access to unmasked secrets belongs at the authorized integration boundary. CLI diagnostics use redacted summaries and presence checks. Validation errors expose fixed guidance and known setting names only. Never publish raw Pydantic errors or exception chains.

Existing Gitleaks CI scans Git history. Local pre-commit remains configured for Ruff. Before sharing files, include newly added tracked content in secret scanning.
