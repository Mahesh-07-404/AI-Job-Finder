FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.12.10-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
COPY apps ./apps
COPY sdk ./sdk
COPY database ./database
COPY engines ./engines
COPY providers ./providers
RUN uv sync --locked --no-dev --no-editable
USER 10001:10001
CMD ["hiring-intelligence-api"]
