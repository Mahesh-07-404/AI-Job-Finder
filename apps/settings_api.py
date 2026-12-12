"""Allowlisted runtime capabilities without provider credentials or URLs."""

from fastapi import APIRouter

from apps.auth import UserService
from providers.research.model_gateway import local_model_enabled
from sdk.core.models.base import DomainModel
from sdk.core.models.research import ResearchBudget

router = APIRouter(prefix="/v1/settings", tags=["settings"])


class WorkspaceCapabilities(DomainModel):
    mode: str
    job_analysis: bool
    contact_reports: bool
    candidate_profiles: bool
    matching: bool
    discovery: bool
    drafts: bool
    applications: bool
    notifications: bool
    worker_enabled: bool
    private_storage: bool
    local_model: bool
    search_enabled: bool
    verification_enabled: bool
    budget: ResearchBudget


@router.get("/capabilities")
async def capabilities(service: UserService) -> WorkspaceCapabilities:
    settings = service.settings
    flags = settings.features
    operator = not settings.supabase.auth_enabled
    return WorkspaceCapabilities(
        mode="operator" if operator else "authenticated",
        job_analysis=operator
        and settings.workflow.worker_enabled
        and flags.job_analysis,
        contact_reports=operator
        and settings.workflow.worker_enabled
        and flags.contact_reporting
        and flags.contact_ownership
        and flags.recruitment_ranking,
        candidate_profiles=flags.candidate_intelligence,
        matching=flags.candidate_intelligence and flags.profile_matching,
        discovery=flags.candidate_intelligence
        and flags.job_discovery
        and bool(service.source_boards()),
        drafts=flags.career_drafts,
        applications=flags.application_tracking,
        notifications=flags.in_app_monitoring,
        worker_enabled=settings.workflow.worker_enabled,
        private_storage=settings.storage.enabled and flags.document_processing,
        local_model=local_model_enabled(settings.ai),
        search_enabled=settings.research.enabled,
        verification_enabled=settings.verification.enabled,
        budget=settings.budgets.for_run(),
    )


@router.get("/sources")
async def allowed_sources(service: UserService) -> dict[str, str]:
    return {
        str(identifier): board for identifier, board in service.source_boards().items()
    }
