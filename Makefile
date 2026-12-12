.PHONY: check build up down

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy apps sdk database engines providers tests scripts/test_m04_database.py
	uv run pytest
	pnpm --filter @hiring-intelligence/web typecheck
	pnpm --filter @hiring-intelligence/web lint
	docker compose config --quiet

build:
	uv build
	pnpm --filter @hiring-intelligence/web build

up:
	docker compose up --build --wait

down:
	docker compose down
