"""Stable private document metadata."""

from uuid import UUID

from sdk.core.models.base import DomainModel
from sdk.core.validation import ContentHash, PositiveCount, Text, UtcTimestamp


class DocumentAsset(DomainModel):
    id: UUID
    owner_id: UUID
    bucket: Text
    object_key: Text
    media_type: Text
    original_filename: Text | None = None
    size_bytes: PositiveCount
    content_hash: ContentHash
    created_at: UtcTimestamp
