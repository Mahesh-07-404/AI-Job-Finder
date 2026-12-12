"""Transaction-scoped repositories with an explicit commit boundary."""

from types import TracebackType
from typing import Self

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.documents import Documents
from database.errors import TransactionError, translate
from database.repositories import (
    Applications,
    Companies,
    Drafts,
    Evidence,
    Jobs,
    Reports,
    Routes,
    Runs,
    Verification,
)


class UnitOfWork:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions
        self._session: AsyncSession | None = None
        self.jobs: Jobs
        self.companies: Companies
        self.routes: Routes
        self.evidence: Evidence
        self.verification: Verification
        self.runs: Runs
        self.reports: Reports
        self.drafts: Drafts
        self.applications: Applications
        self.documents: Documents

    async def __aenter__(self) -> Self:
        if self._session is not None:
            raise TransactionError()
        session = self._sessions()
        try:
            await session.execute(text("SET LOCAL statement_timeout = '30s'"))
        except BaseException as error:
            await session.close()
            if isinstance(error, SQLAlchemyError):
                raise translate(error) from None
            raise
        self._session = session
        self.jobs, self.companies, self.routes = (
            Jobs(session),
            Companies(session),
            Routes(session),
        )
        self.evidence, self.verification = Evidence(session), Verification(session)
        self.runs, self.reports, self.drafts = (
            Runs(session),
            Reports(session),
            Drafts(session),
        )
        self.applications = Applications(session)
        self.documents = Documents(session)
        return self

    async def commit(self) -> None:
        if self._session is None or not self._session.in_transaction():
            raise TransactionError()
        try:
            await self._session.commit()
        except SQLAlchemyError as error:
            raise translate(error) from None
        finally:
            await self._session.close()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._session is not None:
            try:
                await self._session.close()
            finally:
                self._session = None
