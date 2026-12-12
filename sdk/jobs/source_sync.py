"""Contracts for a manually requested, bounded job-source synchronization."""

from typing import Protocol
from uuid import NAMESPACE_URL, UUID, uuid5

from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobPosting


def source_id(board: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"hiring-source:greenhouse:{board}")


class SourceSync(DomainModel):
    source_id: UUID
    status: str
    observed: int = 0
    retained: int = 0
    omitted: int = 0


class ListingBatch(DomainModel):
    listings: tuple[JobPosting, ...]
    observed: int
    omitted: int


class JobSourceConnector(Protocol):
    async def retrieve(self, board: str, limit: int) -> ListingBatch: ...
