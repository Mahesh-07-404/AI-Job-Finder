# Contributing

Read AGENTS.md and the module design. Run the following from the repository root after the locked installs in README.md.

```sh
uv run pre-commit install
uv run ruff check .
uv run ruff format --check .
uv run mypy apps sdk tests
uv run pytest
uv build
pnpm --filter @hiring-intelligence/web typecheck
pnpm --filter @hiring-intelligence/web lint
pnpm --filter @hiring-intelligence/web build
docker compose config --quiet
```

Review lockfile diffs, release notes, advisories and license changes on dependency upgrades.
