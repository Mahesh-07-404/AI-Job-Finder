"""Private candidate workflows on the existing worker."""

from hashlib import sha256

from apps.config import Settings
from database.application_management import public_listing
from database.career import CareerRecords
from database.connection import Database
from engines.research.service import ResearchService
from sdk.career import CareerArtifact, draft, match, propose_skills
from sdk.core.context import ExecutionContext
from sdk.core.enums import DraftType
from sdk.core.errors import ResourceNotFoundError
from sdk.core.models.jobs import JobReference
from sdk.research.models import ResearchInput, ResearchReport
from sdk.workflows.models import TaskResult


class CareerService:
    def __init__(
        self, db: Database, settings: Settings, research: ResearchService
    ) -> None:
        self.db, self.settings, self.research = db, settings, research

    def allowed(self, request: ResearchInput) -> bool:
        flags = self.settings.features
        if request.candidate_id is None or not flags.candidate_intelligence:
            return False
        return {
            "resume_review": flags.document_processing
            and self.settings.storage.enabled,
            "career_match": flags.profile_matching,
            "career_draft": flags.career_drafts,
        }.get(request.objective, False)

    async def run(
        self,
        request: ResearchInput,
        _deps: tuple[TaskResult, ...],
        context: ExecutionContext,
    ) -> TaskResult:
        owner, profile, run_id = context.user_id, request.candidate_id, context.run_id
        if (
            not self.allowed(request)
            or owner is None
            or profile is None
            or run_id is None
        ):
            raise ResourceNotFoundError()
        async with self.db.workflow_transaction() as repo:
            career = CareerRecords(repo)
            await career.scope(owner)
            candidate = await career.profile(profile)
        if candidate is None:
            raise ResourceNotFoundError()
        if request.objective == "resume_review":
            _, parsed = await self.research.read_document(request.subject_id, context)
            if parsed is None:
                return TaskResult(
                    research=ResearchReport(
                        status="partial",
                        objective=request.objective,
                        subject_id=request.subject_id,
                        limitations=("resume_parser_unavailable",),
                    )
                )
            result = CareerArtifact(
                profile_id=profile,
                kind="resume_review",
                result=propose_skills(
                    tuple((item.locator, item.text) for item in parsed.sections)
                ),
            )
        else:
            if self.settings.supabase.auth_enabled:
                async with self.db.workflow_transaction() as repo:
                    job = await public_listing(repo, request.subject_id)
            else:
                async with self.db.unit_of_work() as work:
                    job = await work.jobs.find(JobReference(job_id=request.subject_id))
            if job is None:
                raise ResourceNotFoundError()
            if request.objective == "career_match":
                result = CareerArtifact(
                    profile_id=profile,
                    kind="match",
                    result=match(job, candidate.profile),
                )
            else:
                result = CareerArtifact(
                    profile_id=profile,
                    kind="draft",
                    result=draft(
                        job,
                        candidate.profile,
                        context.started_at,
                        run_id,
                        request.draft_type or DraftType.JOB_APPLICATION,
                    ),
                )
        return TaskResult(
            research=ResearchReport(
                status="complete",
                objective=request.objective,
                subject_id=request.subject_id,
            ),
            career_artifact=result,
            career_profile_digest=sha256(
                candidate.model_dump_json().encode()
            ).hexdigest(),
        )
