"""Verify that a separate worker consumes a durable API-submitted run."""

import asyncio
import os
from time import monotonic
from uuid import uuid4

import httpx

from apps.api.main import create_app
from apps.config import load_settings
from database.connection import database_loop


async def smoke(port: int) -> None:
    token = uuid4().hex
    settings = load_settings(
        env_file=None,
        environ={},
        overrides={
            "APP_ENV": "testing",
            "DB_CONNECTION_MODE": "local",
            "DATABASE_URL": (
                "postgresql://m04_fixture:m04-runtime-fixture"
                f"@127.0.0.1:{port}/postgres"
            ),
            "WORKER_ENABLED": "true",
            "WORKER_POLL_INTERVAL_SECONDS": "0.2",
            "WORKER_HEARTBEAT_SECONDS": "1",
            "WORKFLOW_ADMIN_TOKEN": token,
        },
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://fixture",
        ) as client,
    ):
        path = "/v1/workflows/diagnostic"
        response = await client.post(path, json={"sample": 7})
        if response.status_code != 401:
            raise RuntimeError(
                f"Expected unauthenticated 401, got {response.status_code}."
            )
        headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": uuid4().hex}
        response = await client.post(path, headers=headers, json={"sample": 7})
        response.raise_for_status()
        run_id = response.json()["id"]
        deadline = monotonic() + 45
        while monotonic() < deadline:
            response = await client.get(f"/v1/workflows/{run_id}", headers=headers)
            response.raise_for_status()
            run = response.json()
            if run["state"] == "completed":
                if run["tasks"][-1]["result"]["value"] != 22:
                    raise RuntimeError("The worker returned an unexpected result.")
                readiness = (await client.get("/ready")).json()
                if any(
                    row["name"] == "worker" and row["state"] == "ok"
                    for row in readiness["components"]
                ):
                    print("Worker container completed API work and reported heartbeat.")
                    return
            elif run["state"] in {"failed", "cancelled", "timed_out", "partial"}:
                raise RuntimeError(f"Unexpected workflow state: {run['state']}")
            await asyncio.sleep(0.5)
        raise RuntimeError("Worker result or heartbeat was unavailable before timeout.")


if __name__ == "__main__":
    asyncio.run(smoke(int(os.environ["M04_TEST_PORT"])), loop_factory=database_loop)
