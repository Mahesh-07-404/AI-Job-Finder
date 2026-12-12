"""Private Supabase Storage REST adapter with caller-scoped object keys."""

from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from re import fullmatch
from urllib.parse import urlsplit
from uuid import UUID
from zipfile import BadZipFile, ZipFile

import httpx
from pydantic import SecretStr

from apps.config import Settings
from sdk.core import ExecutionContext
from sdk.core.errors import PolicyViolationError, RepositoryError, ResourceNotFoundError
from sdk.core.interfaces import (
    Capability,
    DocumentUpload,
    ProviderMetadata,
    StoredDocument,
)
from sdk.observability.instrumentation.storage import observe_storage
from sdk.storage.models import DocumentAsset

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT = "text/plain"
TEXT_TYPES = {
    TEXT: "txt",
    "text/markdown": "md",
    "application/json": "json",
    "text/csv": "csv",
}


class StorageError(RepositoryError):
    """Safe error for a rejected storage operation."""


class StorageUnavailableError(StorageError):
    """Storage transport or service is unavailable."""


def validate_upload(
    document: DocumentUpload, allowed: tuple[str, ...], cap: int
) -> None:
    data = document.content
    if not data or len(data) > cap:
        raise PolicyViolationError()
    media = document.media_type
    if (
        media == PDF
        and "pdf" in allowed
        and data.startswith(b"%PDF-")
        and b"%%EOF" in data[-1024:]
    ):
        return
    if media == DOCX and "docx" in allowed:
        try:
            with ZipFile(BytesIO(data)) as archive:
                files = archive.infolist()
                required = {"[Content_Types].xml", "word/document.xml"}
                if (
                    len(files) <= 2048
                    and sum(item.file_size for item in files) <= cap * 5
                    and required <= set(archive.namelist())
                    and not any(
                        "vbaProject" in item.filename or item.flag_bits & 1
                        for item in files
                    )
                ):
                    return
        except BadZipFile:
            pass
    if TEXT_TYPES.get(media) in allowed:
        try:
            text = data.decode("utf-8")
            if all(
                character.isprintable() or character in "\r\n\t" for character in text
            ):
                return
        except UnicodeDecodeError:
            pass
    raise PolicyViolationError()


class SupabaseStorage:
    metadata = ProviderMetadata(
        provider_id="supabase-storage",
        capabilities=(Capability.DOCUMENT_STORAGE,),
    )

    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        endpoint = settings.supabase.url
        bucket = settings.storage.supabase_storage_bucket
        key = settings.supabase.secret_key.get_secret_value()
        if not settings.storage.enabled or not endpoint or not bucket or not key:
            raise StorageError()
        if not fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", bucket):
            raise StorageError()
        self._base = str(endpoint).rstrip("/") + "/storage/v1"
        self._bucket = bucket
        self._headers = {"apikey": key}
        if key.startswith("eyJ"):
            self._headers["Authorization"] = f"Bearer {key}"
        self._client = client
        self._cap = settings.storage.max_file_size_mb * 1024 * 1024
        self._allowed = settings.storage.allowed_file_types

    def _key(self, document_id: UUID, context: ExecutionContext) -> str:
        if context.user_id is None:
            raise PolicyViolationError()
        return f"{context.user_id}/{document_id}"

    async def _call(self, method: str, path: str, **kwargs: object) -> httpx.Response:
        # All caller arguments are provided by fixed internal call sites.
        from typing import Any, cast

        try:
            response = await self._client.request(
                method,
                self._base + path,
                headers=self._headers,
                follow_redirects=False,
                timeout=15,
                **cast("dict[str, Any]", kwargs),
            )
        except httpx.HTTPError:
            raise StorageUnavailableError() from None
        if response.status_code == 404:
            raise ResourceNotFoundError()
        if response.status_code >= 500:
            raise StorageUnavailableError()
        if not response.is_success:
            raise StorageError()
        return response

    async def _private(self) -> None:
        response = await self._call("GET", f"/bucket/{self._bucket}")
        try:
            private = response.json()["public"] is False
        except (ValueError, KeyError, TypeError):
            private = False
        if not private:
            raise PolicyViolationError()

    @observe_storage("store")
    async def store_asset(
        self, document: DocumentUpload, context: ExecutionContext
    ) -> DocumentAsset:
        key = self._key(document.document_id, context)
        validate_upload(document, self._allowed, self._cap)
        await self._private()
        # Passing content-type separately keeps the privileged header set immutable.
        try:
            response = await self._client.post(
                f"{self._base}/object/{self._bucket}/{key}",
                content=document.content,
                headers=self._headers
                | {"Content-Type": document.media_type, "x-upsert": "false"},
                follow_redirects=False,
                timeout=15,
            )
        except httpx.HTTPError:
            raise StorageUnavailableError() from None
        if response.status_code >= 500:
            raise StorageUnavailableError()
        if not response.is_success:
            raise StorageError()
        assert context.user_id is not None
        return DocumentAsset(
            id=document.document_id,
            owner_id=context.user_id,
            bucket=self._bucket,
            object_key=key,
            media_type=document.media_type,
            size_bytes=len(document.content),
            content_hash=sha256(document.content).hexdigest(),
            created_at=datetime.now(UTC),
        )

    async def store(
        self, document: DocumentUpload, context: ExecutionContext
    ) -> StoredDocument:
        stored = await self.store_asset(document, context)
        return StoredDocument(
            document_id=stored.id,
            media_type=stored.media_type,
            size_bytes=stored.size_bytes,
        )

    @observe_storage("read")
    async def read(
        self, document_id: UUID, context: ExecutionContext
    ) -> DocumentUpload | None:
        key = self._key(document_id, context)
        await self._private()
        path = f"{self._base}/object/authenticated/{self._bucket}/{key}"
        try:
            async with self._client.stream(
                "GET",
                path,
                headers=self._headers,
                follow_redirects=False,
                timeout=15,
            ) as response:
                if response.status_code == 404:
                    return None
                if response.status_code >= 500:
                    raise StorageUnavailableError()
                if not response.is_success:
                    raise StorageError()
                data = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    if len(data) + len(chunk) > self._cap:
                        raise PolicyViolationError()
                    data.extend(chunk)
                return DocumentUpload(
                    document_id=document_id,
                    content=bytes(data),
                    media_type=response.headers.get(
                        "content-type", "application/octet-stream"
                    ).partition(";")[0],
                )
        except httpx.HTTPError:
            raise StorageUnavailableError() from None

    @observe_storage("delete")
    async def delete(self, document_id: UUID, context: ExecutionContext) -> None:
        key = self._key(document_id, context)
        await self._private()
        await self._call("DELETE", f"/object/{self._bucket}", json={"prefixes": [key]})

    @observe_storage("sign")
    async def sign(
        self, document_id: UUID, context: ExecutionContext, ttl: int = 60
    ) -> SecretStr:
        key = self._key(document_id, context)
        if not 1 <= ttl <= 300:
            raise PolicyViolationError()
        await self._private()
        response = await self._call(
            "POST",
            f"/object/sign/{self._bucket}/{key}",
            json={"expiresIn": ttl},
        )
        try:
            path = response.json()["signedURL"]
            signed = urlsplit(path)
            if (
                not isinstance(path, str)
                or signed.netloc
                or signed.scheme
                or (signed.path != f"/object/sign/{self._bucket}/{key}")
            ):
                raise ValueError()
        except (ValueError, KeyError, TypeError, AttributeError):
            raise StorageError() from None
        return SecretStr(self._base + path)
