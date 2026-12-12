"""Explicit engine lifecycle shared by API, CLI and future workers."""

from asyncio import AbstractEventLoop, SelectorEventLoop, timeout
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from apps.config import Settings
from database.audit import insert_audit
from database.errors import DatabaseUnavailableError, translate
from database.unit_of_work import UnitOfWork
from database.workflows import WorkflowRecords
from sdk.observability.audit import AuditEvent
from sdk.observability.instrumentation.sqlalchemy import install_sqlalchemy


class Database:
    def __init__(self, settings: Settings) -> None:
        url = settings.database_url.get_secret_value()
        self.settings = settings
        self._engine: AsyncEngine | None = None
        if url:
            opts = settings.database
            self._engine = create_async_engine(
                url,
                hide_parameters=True,
                echo=False,
                pool_size=opts.pool_size,
                max_overflow=opts.max_overflow,
                pool_timeout=opts.pool_timeout_seconds,
                pool_recycle=opts.pool_recycle_seconds,
                pool_pre_ping=opts.pool_pre_ping,
                connect_args={"connect_timeout": opts.connect_timeout_seconds},
            )
            install_sqlalchemy(self._engine)

    def unit_of_work(self) -> UnitOfWork:
        if self._engine is None:
            raise DatabaseUnavailableError()
        return UnitOfWork(
            async_sessionmaker(
                self._engine, expire_on_commit=False, close_resets_only=False
            )
        )

    @asynccontextmanager
    async def workflow_transaction(self) -> AsyncIterator[WorkflowRecords]:
        if self._engine is None:
            raise DatabaseUnavailableError()
        try:
            async with self._engine.begin() as connection:
                await connection.execute(text("SET LOCAL statement_timeout = '5s'"))
                yield WorkflowRecords(connection)
        except SQLAlchemyError as error:
            raise translate(error) from None

    async def status(self) -> str:
        if self._engine is None:
            return "not_configured"
        try:
            async with timeout(5), self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
                compatible = await connection.scalar(
                    text(
                        "SELECT to_regclass('hiring.document_assets') IS NOT NULL "
                        "AND to_regclass('hiring.workflow_queue') IS NOT NULL "
                        "AND to_regclass('hiring.audit_events') IS NOT NULL "
                        "AND EXISTS (SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema = 'hiring' AND table_name = 'jobs' "
                        "AND column_name = 'salary_min')"
                    )
                )
                return "connected" if compatible else "schema_missing"
        except (SQLAlchemyError, TimeoutError):
            return "unavailable"

    async def worker_recent(self, *, seconds: int = 30) -> str:
        """Report whether a durable worker heartbeat exists for the window."""
        if self._engine is None:
            return "not_configured"
        try:
            async with timeout(5), self._engine.connect() as connection:
                recent = await connection.scalar(
                    text(
                        "select exists (select 1 from "
                        "hiring.workflow_worker_heartbeat where observed_at >= "
                        "now() - make_interval(secs => :seconds))"
                    ),
                    {"seconds": seconds},
                )
                return "available" if recent else "stale"
        except (SQLAlchemyError, TimeoutError):
            return "unavailable"

    async def append_audit(self, event: AuditEvent) -> None:
        if self._engine is None:
            raise DatabaseUnavailableError()
        try:
            async with self._engine.begin() as connection:
                await insert_audit(connection, event)
        except SQLAlchemyError as error:
            raise translate(error) from None

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()


def database_loop(use_subprocess: bool = False) -> AbstractEventLoop:
    return SelectorEventLoop()
