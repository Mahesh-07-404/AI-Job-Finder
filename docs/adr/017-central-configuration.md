# ADR-017 Centralized configuration snapshots

Accepted. Use a single trusted-source loader with frozen Pydantic Settings sections in the application layer. Favor per-startup snapshots over globals or per-provider environment readers. This gives repeatable precedence and isolated test injection. Configuration changes require rebuilding the snapshot or restarting the process.
