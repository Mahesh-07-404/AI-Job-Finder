import asyncio

import httpx

from apps.api.main import create_app
from apps.config import load_settings
from apps.settings_api import capabilities
from apps.workflow_service import WorkflowService
from database.connection import Database


def test_settings_capabilities_do_not_serialize_credentials_or_provider_endpoints() -> (
    None
):
    settings = load_settings(
        env_file=None,
        environ={
            "SUPABASE_URL": "https://private-fixture.example.org",
            "SUPABASE_SECRET_KEY": "synthetic-private-secret",
            "OPENAI_API_KEY": "synthetic-provider-secret",
        },
    )

    async def check() -> None:
        db = Database(settings)
        try:
            result = await capabilities(WorkflowService(db, settings))
            public = result.model_dump_json()
            assert "synthetic-" not in public
            assert "private-fixture" not in public
            assert not result.job_analysis
            assert result.budget.max_requests > 0
        finally:
            await db.close()

    asyncio.run(check())


def test_workspace_declines_unknown_origins_and_marks_api_replies_private() -> None:
    settings = load_settings(
        env_file=None,
        environ={
            "SECURITY_ALLOWED_ORIGINS": '["https://workspace.example.org"]',
        },
    )

    async def check() -> None:
        app = create_app(settings)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://fixture",
        ) as client:
            allowed = await client.options(
                "/v1/me",
                headers={
                    "Origin": "https://workspace.example.org",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "authorization",
                },
            )
            assert (
                allowed.headers["access-control-allow-origin"]
                == "https://workspace.example.org"
            )
            denied = await client.options(
                "/v1/me",
                headers={
                    "Origin": "https://other.example.org",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert denied.status_code == 400
            assert "access-control-allow-origin" not in denied.headers
            result = await client.get("/v1/me")
            assert result.status_code == 404
            assert result.headers["cache-control"] == "private, no-store"

    asyncio.run(check())
