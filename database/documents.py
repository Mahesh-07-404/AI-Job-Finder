"""Stable document metadata stored separately from object bytes."""

from uuid import UUID

from sqlalchemy import delete

from database import models as m
from database.repositories import Repository
from sdk.storage.models import DocumentAsset


class Documents(Repository):
    async def create(self, asset: DocumentAsset) -> None:
        await self.append_row(
            m.document_assets,
            asset.id,
            asset,
            bucket=asset.bucket,
            object_key=asset.object_key,
            content_hash=asset.content_hash,
            size_bytes=asset.size_bytes,
            created_at=asset.created_at,
        )

    async def get(self, document_id: UUID, owner_id: UUID) -> DocumentAsset | None:
        asset = await self.one(DocumentAsset, m.document_assets, document_id)
        return asset if asset and asset.owner_id == owner_id else None

    async def remove(self, document_id: UUID, owner_id: UUID) -> None:
        table = m.document_assets
        await self.execute(
            delete(table).where(
                table.c.id == document_id,
                table.c.payload["owner_id"].astext == str(owner_id),
            )
        )
