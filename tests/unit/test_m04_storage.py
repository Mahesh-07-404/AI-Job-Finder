import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest

from apps.config import load_settings
from sdk.core import ExecutionContext
from sdk.core.errors import PolicyViolationError
from sdk.core.interfaces import DocumentStorageProvider, DocumentUpload
from sdk.storage.adapters.supabase import SupabaseStorage


def test_private_storage_and_validation() -> None:
    async def exercise() -> None:
        user, doc = uuid4(), uuid4()
        context = ExecutionContext(started_at=datetime.now(UTC), user_id=user)
        upload = DocumentUpload(
            document_id=doc, media_type="text/plain", content=b"example"
        )
        settings = load_settings(
            env_file=None,
            environ={
                "SECURITY_ALLOW_EXTERNAL_PROVIDERS": "true",
                "STORAGE_ENABLED": "true",
                "SUPABASE_URL": "https://example.invalid",
                "SUPABASE_STORAGE_BUCKET": "private",
                "SUPABASE_SECRET_KEY": "synthetic-storage-key",
            },
        )
        public = False

        def serve(request: httpx.Request) -> httpx.Response:
            assert request.headers["apikey"] == "synthetic-storage-key"
            if request.url.path.endswith("/bucket/private"):
                return httpx.Response(200, json={"public": public})
            if request.method == "DELETE":
                assert f"{user}/{doc}".encode() in request.content
                return httpx.Response(200)
            assert f"{user}/{doc}" in request.url.path
            if "/object/sign/" in request.url.path:
                return httpx.Response(
                    200,
                    json={
                        "signedURL": f"/object/sign/private/{user}/{doc}?token=fixture",
                    },
                )
            if request.method == "GET":
                return httpx.Response(
                    200, content=b"example", headers={"Content-Type": "text/plain"}
                )
            assert request.headers["x-upsert"] == "false"
            return httpx.Response(200)

        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            storage = SupabaseStorage(settings, client)
            adapter: DocumentStorageProvider = storage
            assert (await adapter.store(upload, context)).size_bytes == 7
            assert await adapter.read(doc, context) == upload
            signed = await storage.sign(doc, context)
            assert "token=fixture" not in repr(signed)
            assert signed.get_secret_value().endswith("?token=fixture")
            await adapter.delete(doc, context)
            with pytest.raises(PolicyViolationError):
                await adapter.store(
                    DocumentUpload(
                        document_id=doc, media_type="application/pdf", content=b"fake"
                    ),
                    context,
                )
            public = True
            with pytest.raises(PolicyViolationError):
                await adapter.store(upload, context)

    asyncio.run(exercise())
