"""Safe SDK exceptions and serializable error details."""

from enum import StrEnum
from typing import ClassVar, Self
from uuid import UUID

from pydantic import model_validator

from sdk.core.models.base import DomainModel


class ErrorCode(StrEnum):
    INTERNAL = "internal"
    CONFIGURATION = "configuration"
    DOMAIN_VALIDATION = "domain_validation"
    UNSUPPORTED_SOURCE = "unsupported_source"
    SOURCE_ACCESS_DENIED = "source_access_denied"
    SOURCE_UNAVAILABLE = "source_unavailable"
    ENTITY_RESOLUTION = "entity_resolution"
    EVIDENCE = "evidence"
    EVIDENCE_CONFLICT = "evidence_conflict"
    VERIFICATION = "verification"
    PROVIDER = "provider"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_RATE_LIMIT = "provider_rate_limit"
    PROVIDER_AUTHENTICATION = "provider_authentication"
    PROVIDER_TIMEOUT = "provider_timeout"
    BUDGET_EXCEEDED = "budget_exceeded"
    POLICY_VIOLATION = "policy_violation"
    WORKFLOW = "workflow"
    REPOSITORY = "repository"
    RESOURCE_NOT_FOUND = "resource_not_found"


class ErrorOperation(StrEnum):
    READ = "read"
    WRITE = "write"
    RESEARCH = "research"
    VERIFY = "verify"
    GENERATE = "generate"


_RETRYABLE = frozenset(
    {
        ErrorCode.SOURCE_UNAVAILABLE,
        ErrorCode.PROVIDER_UNAVAILABLE,
        ErrorCode.PROVIDER_RATE_LIMIT,
        ErrorCode.PROVIDER_TIMEOUT,
    }
)


def _message(code: ErrorCode) -> str:
    return code.value.replace("_", " ").capitalize() + "."


class ErrorContext(DomainModel):
    """Only allowlisted metadata can travel with a serialized error."""

    resource_id: UUID | None = None
    operation: ErrorOperation | None = None


class ErrorDetail(DomainModel):
    code: ErrorCode
    message: str
    retryable: bool
    correlation_id: UUID | None = None
    context: ErrorContext | None = None

    @model_validator(mode="after")
    def validate_public_fields(self) -> Self:
        if self.message != _message(self.code) or self.retryable != (
            self.code in _RETRYABLE
        ):
            raise ValueError(
                "Error message and retryability must match the public code."
            )
        return self


class HiringIntelligenceError(Exception):
    """Base exception carrying a safe public error, independent of vendor errors."""

    code: ClassVar[ErrorCode] = ErrorCode.INTERNAL

    def __init__(
        self,
        *,
        correlation_id: UUID | None = None,
        context: ErrorContext | None = None,
    ) -> None:
        super().__init__(_message(self.code))
        self.detail = ErrorDetail(
            code=self.code,
            message=_message(self.code),
            retryable=self.code in _RETRYABLE,
            correlation_id=correlation_id,
            context=context,
        )


class ConfigurationError(HiringIntelligenceError):
    code = ErrorCode.CONFIGURATION


class DomainValidationError(HiringIntelligenceError):
    code = ErrorCode.DOMAIN_VALIDATION


class UnsupportedSourceError(HiringIntelligenceError):
    code = ErrorCode.UNSUPPORTED_SOURCE


class SourceAccessDeniedError(HiringIntelligenceError):
    code = ErrorCode.SOURCE_ACCESS_DENIED


class SourceUnavailableError(HiringIntelligenceError):
    code = ErrorCode.SOURCE_UNAVAILABLE


class EntityResolutionError(HiringIntelligenceError):
    code = ErrorCode.ENTITY_RESOLUTION


class EvidenceError(HiringIntelligenceError):
    code = ErrorCode.EVIDENCE


class EvidenceConflictError(EvidenceError):
    code = ErrorCode.EVIDENCE_CONFLICT


class VerificationError(HiringIntelligenceError):
    code = ErrorCode.VERIFICATION


class ProviderError(HiringIntelligenceError):
    code = ErrorCode.PROVIDER


class ProviderUnavailableError(ProviderError):
    code = ErrorCode.PROVIDER_UNAVAILABLE


class ProviderRateLimitError(ProviderError):
    code = ErrorCode.PROVIDER_RATE_LIMIT


class ProviderAuthenticationError(ProviderError):
    code = ErrorCode.PROVIDER_AUTHENTICATION


class ProviderTimeoutError(ProviderError):
    code = ErrorCode.PROVIDER_TIMEOUT


class BudgetExceededError(HiringIntelligenceError):
    code = ErrorCode.BUDGET_EXCEEDED


class PolicyViolationError(HiringIntelligenceError):
    code = ErrorCode.POLICY_VIOLATION


class WorkflowError(HiringIntelligenceError):
    code = ErrorCode.WORKFLOW


class RepositoryError(HiringIntelligenceError):
    code = ErrorCode.REPOSITORY


class ResourceNotFoundError(HiringIntelligenceError):
    code = ErrorCode.RESOURCE_NOT_FOUND
