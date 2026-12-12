"""Owner-scoped draft management with immutable revisions."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import TypeAdapter, ValidationError

from apps.auth import UserService
from database.application_management import ApplicationManagement, public_listing
from database.career import CareerRecords
from sdk.application_management import DraftEdit, DraftVersion
from sdk.career import CareerDraftType
from sdk.career import draft as generate
from sdk.core.enums import DraftStatus
from sdk.core.models.jobs import JobPosting
from sdk.core.models.outreach import OutreachDraft


def draft_management(service: UserService) -> None:
    if not service.settings.features.career_drafts:
        raise HTTPException(404)


router = APIRouter(
    prefix="/v1/drafts",
    tags=["drafts"],
    dependencies=[Depends(draft_management)],
)


async def owned(career: CareerRecords, draft_id: UUID) -> OutreachDraft:
    artifact = await career.artifact(draft_id)
    if (
        artifact is None
        or artifact.kind != "draft"
        or not isinstance(artifact.result, OutreachDraft)
    ):
        raise HTTPException(404)
    return artifact.result


@router.get("")
async def list_drafts(
    service: UserService,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> tuple[DraftVersion, ...]:
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        access = ApplicationManagement(repo)
        await career.scope(service.owner_id)
        rows = await repo.rows(
            "select id from hiring.career_artifacts where kind='draft' "
            "order by id offset :offset limit :limit",
            offset=offset,
            limit=limit,
        )
        items = []
        for row in rows:
            draft = await owned(career, row["id"])
            items.append((await access.versions(draft, limit=1))[0])
        return tuple(items)


@router.get("/{draft_id}")
async def fetch(draft_id: UUID, service: UserService) -> DraftVersion:
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        draft = await owned(career, draft_id)
        return (await ApplicationManagement(repo).versions(draft, limit=1))[0]


@router.get("/{draft_id}/revisions")
async def history(
    draft_id: UUID,
    service: UserService,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> tuple[DraftVersion, ...]:
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        await career.scope(service.owner_id)
        return await ApplicationManagement(repo).versions(
            await owned(career, draft_id), offset=offset, limit=limit
        )


async def revise(
    service: UserService,
    draft_id: UUID,
    expected: int,
    *,
    edit: DraftEdit | None = None,
    archived: bool | None = None,
    regenerate: bool = False,
) -> DraftVersion:
    async with service.db.workflow_transaction() as repo:
        career = CareerRecords(repo)
        access = ApplicationManagement(repo)
        await career.scope(service.owner_id)
        artifact = await career.artifact(draft_id)
        if artifact is None:
            raise HTTPException(404)
        candidate = await career.profile(artifact.profile_id, lock=True)
        if candidate is None:
            raise HTTPException(404)
        original = await owned(career, draft_id)
        current = (await access.versions(original, limit=1))[0]
        if current.draft.revision != expected or (
            (edit or regenerate) and current.archived
        ):
            raise HTTPException(409)
        update: dict[str, object] = {
            "revision": expected + 1,
            "updated_at": service.clock(),
        }
        if edit is not None:
            update.update(
                subject=edit.subject, body=edit.body, status=DraftStatus.EDITED
            )
        if regenerate:
            job_id = current.draft.job_id
            if job_id is None:
                raise HTTPException(409)
            try:
                kind = TypeAdapter(CareerDraftType).validate_python(
                    current.draft.draft_type
                )
            except ValidationError:
                raise HTTPException(409) from None
            if service.settings.supabase.auth_enabled:
                job = await public_listing(repo, job_id)
            else:
                rows = await repo.rows(
                    "select payload from hiring.jobs where id=:id", id=job_id
                )
                job = JobPosting.model_validate(rows[0]["payload"]) if rows else None
            if job is None:
                raise HTTPException(404)
            fresh = generate(job, candidate.profile, service.clock(), draft_id, kind)
            update.update(
                subject=fresh.subject,
                body=fresh.body,
                status=DraftStatus.GENERATED,
                supporting_candidate_facts=fresh.supporting_candidate_facts,
            )
        result = DraftVersion(
            draft=OutreachDraft.model_validate(current.draft.model_dump() | update),
            archived=current.archived if archived is None else archived,
        )
        await access.add_version(result)
        return result


@router.put("/{draft_id}")
async def edit(draft_id: UUID, body: DraftEdit, service: UserService) -> DraftVersion:
    return await revise(service, draft_id, body.expected_revision, edit=body)


@router.post("/{draft_id}/archive")
async def archive(
    draft_id: UUID,
    service: UserService,
    expected_revision: Annotated[int, Query(ge=1)],
    archived: bool = True,
) -> DraftVersion:
    return await revise(service, draft_id, expected_revision, archived=archived)


@router.post("/{draft_id}/regenerate")
async def regenerate(
    draft_id: UUID,
    service: UserService,
    expected_revision: Annotated[int, Query(ge=1)],
) -> DraftVersion:
    return await revise(service, draft_id, expected_revision, regenerate=True)


@router.get("/{draft_id}/export", response_class=PlainTextResponse)
async def export(
    draft_id: UUID,
    service: UserService,
    format: Literal["text", "markdown"] = "text",
) -> PlainTextResponse:
    draft = (await fetch(draft_id, service)).draft
    subject = " ".join((draft.subject or "Draft").split())
    heading = "# " if format == "markdown" else ""
    extension = "md" if format == "markdown" else "txt"
    filename = f"draft-{draft.id}.{extension}"
    return PlainTextResponse(
        f"{heading}{subject}\n\n{draft.body}\n",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
