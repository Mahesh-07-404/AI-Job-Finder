# Local setup

Install Python 3.12, uv, Node 22, the pinned pnpm and local Docker. Use `uv sync --locked` and `pnpm install --frozen-lockfile`. Copy `.env.example` into local configuration and fill only authorized values. The disposable database suite requires no hosted credentials. Run the API, PostgreSQL worker and `pnpm --filter @hiring-intelligence/web dev` for the local workspace.
