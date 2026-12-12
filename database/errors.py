"""Safe translations of persistence failures."""

from sqlalchemy.exc import DBAPIError, OperationalError, SQLAlchemyError, TimeoutError

from sdk.core.errors import RepositoryError


class DatabaseUnavailableError(RepositoryError):
    """The database or its pool is unavailable."""


class IntegrityConstraintError(RepositoryError):
    """The database rejected a constraint violation."""


class DuplicateRecordError(IntegrityConstraintError):
    """A primary key or unique key already exists."""


class ConcurrencyConflictError(RepositoryError):
    """A newer state prevents this write."""


class TransactionError(RepositoryError):
    """The transaction is no longer usable."""


def translate(error: SQLAlchemyError) -> RepositoryError:
    if isinstance(error, DBAPIError):
        state = getattr(error.orig, "sqlstate", None)
        if state == "23505":
            return DuplicateRecordError()
        if isinstance(state, str) and state.startswith("23"):
            return IntegrityConstraintError()
        if state in {"40001", "40P01"}:
            return ConcurrencyConflictError()
    if isinstance(error, (OperationalError, TimeoutError)):
        return DatabaseUnavailableError()
    return TransactionError()
