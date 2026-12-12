"""Async implementations of the existing domain repository ports."""

from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Result, Table, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Executable

from database import models as m
from database.errors import (
    ConcurrencyConflictError,
    IntegrityConstraintError,
    translate,
)
from sdk.company.entity_resolution import normalize_name
from sdk.core import (
    ApplicationRecord,
    ApplicationStatusChange,
    CompanyIdentity,
    DraftRevision,
    EvidenceRecord,
    EvidenceReference,
    HiringIntelligenceReport,
    JobPosting,
    JobReference,
    OutreachDraft,
    RecruitmentRoute,
    ResearchRun,
    VerificationResult,
)
from sdk.core.enums import DraftStatus, EvidenceStatus
from sdk.core.errors import RepositoryError, ResourceNotFoundError
from sdk.core.interfaces import Capability, ProviderMetadata
from sdk.core.models.base import DomainModel


def decode[T: DomainModel](model: type[T], payload: object) -> T:
    try:
        return model.model_validate(payload)
    except ValidationError:
        raise RepositoryError() from None


class Repository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def execute(self, statement: Executable) -> Result[Any]:
        try:
            return await self._session.execute(statement)
        except SQLAlchemyError as error:
            raise translate(error) from None

    async def one[T: DomainModel](
        self,
        model: type[T],
        table: Table,
        uid: UUID,
        *,
        lock: bool = False,
    ) -> T | None:
        stmt = select(table.c.payload).where(table.c.id == uid)
        result = await self.execute(stmt.with_for_update() if lock else stmt)
        payload = result.scalar_one_or_none()
        return None if payload is None else decode(model, payload)

    async def many[T: DomainModel](
        self,
        model: type[T],
        statement: Executable,
    ) -> tuple[T, ...]:
        return tuple(
            decode(model, item) for item in (await self.execute(statement)).scalars()
        )

    async def append_row(
        self,
        table: Table,
        uid: UUID,
        entity: DomainModel,
        **columns: object,
    ) -> None:
        await self.execute(
            insert(table).values(
                id=uid,
                payload=entity.model_dump(mode="json"),
                **columns,
            )
        )

    async def save_row(
        self,
        table: Table,
        uid: UUID,
        entity: DomainModel,
        **columns: object,
    ) -> bool:
        data = {"payload": entity.model_dump(mode="json"), **columns}
        stmt = insert(table).values(id=uid, **data)
        result = await self.execute(
            stmt.on_conflict_do_update(
                index_elements=[table.c.id],
                set_=data,
                where=table.c.payload != stmt.excluded.payload,
            ).returning(table.c.id)
        )
        return result.scalar_one_or_none() is not None

    async def require_evidence(
        self,
        ref: EvidenceReference,
        *,
        supported: bool = False,
    ) -> None:
        record = await self.one(EvidenceRecord, m.evidence_records, ref.record_id)
        if record is None or record.reference() != ref:
            raise IntegrityConstraintError()
        if supported and record.status != EvidenceStatus.SUPPORTED:
            raise IntegrityConstraintError()


class Jobs(Repository):
    async def page(self, offset: int, limit: int) -> tuple[JobPosting, ...]:
        t = m.jobs
        return await self.many(
            JobPosting,
            select(t.c.payload).order_by(t.c.id).offset(offset).limit(limit),
        )

    async def possible_duplicates(self, job: JobPosting) -> tuple[UUID, ...]:
        if not job.company_name:
            return ()
        t = m.jobs
        result = await self.execute(
            select(t.c.id)
            .where(
                t.c.id != job.id,
                func.lower(t.c.title) == job.title.lower(),
                func.lower(t.c.payload["company_name"].astext)
                == job.company_name.lower(),
            )
            .order_by(t.c.id)
            .limit(5)
        )
        return tuple(result.scalars())

    async def find(self, reference: JobReference) -> JobPosting | None:
        t = m.jobs
        stmt = select(t.c.payload)
        if reference.job_id is not None:
            stmt = stmt.where(t.c.id == reference.job_id)
        if reference.external_id is not None:
            stmt = stmt.where(
                t.c.external_id == reference.external_id, t.c.source == reference.source
            )
        if reference.canonical_url is not None:
            stmt = stmt.where(t.c.canonical_url == str(reference.canonical_url))
        row = (await self.execute(stmt)).scalar_one_or_none()
        return None if row is None else decode(JobPosting, row)

    async def save(self, job: JobPosting) -> None:
        changed = await self.save_row(
            m.jobs,
            job.id,
            job,
            company_id=job.company_id,
            source=job.source,
            external_id=job.external_id,
            status=job.status,
            canonical_url=str(job.canonical_url) if job.canonical_url else None,
            title=job.title,
            first_observed_at=job.first_observed_at,
            last_verified_at=job.last_verified_at,
            application_url=str(job.official_application_url)
            if job.official_application_url
            else None,
            salary_min=job.salary.minimum if job.salary else None,
            salary_max=job.salary.maximum if job.salary else None,
        )
        if changed:
            from datetime import UTC, datetime

            await self.append_row(
                m.job_versions,
                uuid4(),
                job,
                job_id=job.id,
                observed_at=datetime.now(UTC),
            )

    async def versions(
        self, job_id: UUID, *, offset: int = 0, limit: int = 50
    ) -> tuple[JobPosting, ...]:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError("Invalid page bounds.")
        t = m.job_versions
        return await self.many(
            JobPosting,
            select(t.c.payload)
            .where(t.c.job_id == job_id)
            .order_by(t.c.observed_at, t.c.id)
            .offset(offset)
            .limit(limit),
        )


class Companies(Repository):
    async def find_by_name(self, name: str, limit: int) -> tuple[CompanyIdentity, ...]:
        t = m.companies
        return await self.many(
            CompanyIdentity,
            select(t.c.payload)
            .where(t.c.normalized_name == name.casefold())
            .order_by(t.c.id)
            .limit(limit),
        )

    async def name_candidates(
        self, name: str, limit: int = 10
    ) -> tuple[CompanyIdentity, ...]:
        t = m.companies
        key = normalize_name(name)
        if not key:
            return ()
        spaced = func.btrim(
            func.regexp_replace(t.c.normalized_name, "[^[:alnum:]]+", " ", "g")
        )
        normalized = func.regexp_replace(
            spaced, r"( +(inc|ltd|limited|llc|corp|corporation|pvt|plc))+$", ""
        )
        return await self.many(
            CompanyIdentity,
            select(t.c.payload).where(normalized == key).order_by(t.c.id).limit(limit),
        )

    async def page(self, offset: int, limit: int) -> tuple[CompanyIdentity, ...]:
        t = m.companies
        return await self.many(
            CompanyIdentity,
            select(t.c.payload).order_by(t.c.id).offset(offset).limit(limit),
        )

    async def get(self, company_id: UUID) -> CompanyIdentity | None:
        return await self.one(CompanyIdentity, m.companies, company_id)

    async def find_by_domain(
        self, hostname: str, *, limit: int | None = None
    ) -> tuple[CompanyIdentity, ...]:
        t, d = m.companies, m.company_domains
        return await self.many(
            CompanyIdentity,
            select(t.c.payload)
            .join(
                d,
                d.c.company_id == t.c.id,
            )
            .where(d.c.hostname == hostname.lower())
            .order_by(t.c.id)
            .limit(limit),
        )

    async def save(self, company: CompanyIdentity) -> None:
        if await self.save_row(
            m.companies,
            company.id,
            company,
            normalized_name=(company.official_name or "").casefold(),
            official_name=company.official_name,
            website=str(company.website) if company.website else None,
            careers_url=str(company.careers_url) if company.careers_url else None,
        ):
            t = m.company_domains
            await self.execute(delete(t).where(t.c.company_id == company.id))
            for domain in company.domains:
                await self.append_row(
                    t,
                    uuid4(),
                    domain,
                    company_id=company.id,
                    hostname=domain.hostname,
                    status=domain.status,
                )


class Routes(Repository):
    async def get(self, route_id: UUID) -> RecruitmentRoute | None:
        return await self.one(RecruitmentRoute, m.recruitment_routes, route_id)

    async def list_for_job_scope(
        self,
        company_id: UUID,
        job_id: UUID,
        *,
        limit: int,
    ) -> tuple[RecruitmentRoute, ...]:
        t = m.recruitment_routes
        return await self.many(
            RecruitmentRoute,
            select(t.c.payload)
            .where(
                t.c.company_id == company_id,
                (t.c.job_id == job_id) | t.c.job_id.is_(None),
            )
            .order_by(t.c.job_id.is_(None), t.c.id)
            .limit(limit),
        )

    async def list_for_company(
        self, company_id: UUID, *, limit: int | None = None
    ) -> tuple[RecruitmentRoute, ...]:
        t = m.recruitment_routes
        return await self.many(
            RecruitmentRoute,
            select(t.c.payload)
            .where(
                t.c.company_id == company_id,
            )
            .order_by(t.c.id)
            .limit(limit),
        )

    async def save(self, route: RecruitmentRoute) -> None:
        route = decode(RecruitmentRoute, route)
        for ref in route.evidence:
            await self.require_evidence(ref, supported=True)
        primary = next(
            (ref for ref in route.evidence if ref.job_id == route.job_id),
            route.evidence[0],
        )
        await self.save_row(
            m.recruitment_routes,
            route.id,
            route,
            company_id=route.company_id,
            job_id=route.job_id,
            primary_evidence=primary.record_id,
            route_type=route.route_type,
            email=route.email,
            url=str(route.url) if route.url else None,
        )


class Evidence(Repository):
    metadata = ProviderMetadata(
        provider_id="postgresql", capabilities=(Capability.EVIDENCE_STORAGE,)
    )

    async def get(self, record_id: UUID) -> EvidenceRecord | None:
        return await self.one(EvidenceRecord, m.evidence_records, record_id)

    async def list_for_claim(
        self, claim_id: UUID, *, limit: int | None = None, offset: int = 0
    ) -> tuple[EvidenceRecord, ...]:
        t = m.evidence_records
        order = t.c.observed_at.desc() if limit is not None else t.c.observed_at
        return await self.many(
            EvidenceRecord,
            select(t.c.payload)
            .where(
                t.c.claim_id == claim_id,
            )
            .order_by(order, t.c.id)
            .limit(limit)
            .offset(offset),
        )

    async def list_for_subject(
        self, subject_id: UUID, limit: int = 50
    ) -> tuple[EvidenceRecord, ...]:
        records, claims = m.evidence_records, m.evidence_claims
        return await self.many(
            EvidenceRecord,
            select(records.c.payload)
            .join(claims, records.c.claim_id == claims.c.id)
            .where(claims.c.subject_id == subject_id)
            .order_by(records.c.observed_at.desc(), records.c.id)
            .limit(limit),
        )

    async def append(self, record: EvidenceRecord) -> None:
        record = decode(EvidenceRecord, record)
        for ref in record.contradictions:
            await self.require_evidence(ref)
        source, claim = record.source, record.claim
        for t, uid, entity, columns in (
            (
                m.research_sources,
                source.id,
                source,
                {
                    "url": str(source.url) if source.url else None,
                    "permission": source.policy.permission,
                    "retrieved_at": source.retrieved_at,
                    "content_hash": source.content_hash,
                },
            ),
            (
                m.evidence_claims,
                claim.id,
                claim,
                {
                    "subject_id": claim.subject_id,
                    "category": claim.category,
                    "job_id": claim.job_id,
                },
            ),
        ):
            payload = entity.model_dump(mode="json")
            await self.execute(
                insert(t)
                .values(id=uid, payload=payload, **columns)
                .on_conflict_do_nothing(index_elements=[t.c.id])
            )
            current = await self.one(type(entity), t, uid)
            if current != entity:
                raise IntegrityConstraintError()
        await self.append_row(
            m.evidence_records,
            record.id,
            record,
            claim_id=claim.id,
            source_id=source.id,
            status=record.status,
            observed_at=record.observed_at,
            locator=record.locator,
            excerpt=record.excerpt,
        )


class Verification(Repository):
    async def list_for_route(self, route_id: UUID) -> tuple[VerificationResult, ...]:
        t = m.verification_results
        return await self.many(
            VerificationResult,
            select(t.c.payload)
            .where(
                t.c.route_id == route_id,
            )
            .order_by(t.c.observed_at.desc(), t.c.id),
        )

    async def append(self, observation: VerificationResult) -> None:
        observation = decode(VerificationResult, observation)
        for assessment in (
            observation.provenance,
            observation.ownership,
            observation.relevance,
            observation.freshness,
        ):
            for ref in assessment.evidence:
                await self.require_evidence(
                    ref, supported=assessment.status == EvidenceStatus.SUPPORTED
                )
            for ref in assessment.contradictions:
                await self.require_evidence(ref)
        await self.append_row(
            m.verification_results,
            observation.id,
            observation,
            route_id=observation.route_id,
            observed_at=observation.observed_at,
            provenance=observation.provenance.status,
            ownership=observation.ownership.status,
            relevance=observation.relevance.status,
            freshness=observation.freshness.status,
            deliverability=observation.deliverability.status,
            provider_id=observation.deliverability.provider_id,
        )


class Runs(Repository):
    @staticmethod
    def _state_columns(run: ResearchRun) -> dict[str, object]:
        return {
            "stage": run.progress.stage if run.progress else None,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "estimated_cost": run.progress.usage.estimated_cost
            if run.progress
            else None,
        }

    async def get(self, run_id: UUID) -> ResearchRun | None:
        return await self.one(ResearchRun, m.research_runs, run_id)

    async def create(self, run: ResearchRun) -> None:
        await self.append_row(
            m.research_runs,
            run.id,
            run,
            state=run.state,
            created_at=run.created_at,
            idempotency_key=run.request.idempotency_key,
            **self._state_columns(run),
        )

    async def compare_and_set(
        self, expected: ResearchRun, updated: ResearchRun
    ) -> bool:
        if (expected.id, expected.request, expected.created_at) != (
            updated.id,
            updated.request,
            updated.created_at,
        ):
            raise IntegrityConstraintError()
        updated = decode(ResearchRun, updated)
        t = m.research_runs
        result = await self.execute(
            update(t)
            .where(
                t.c.id == expected.id,
                t.c.payload == expected.model_dump(mode="json"),
            )
            .values(
                payload=updated.model_dump(mode="json"),
                state=updated.state,
                **self._state_columns(updated),
            )
            .returning(t.c.id)
        )
        return result.scalar_one_or_none() is not None


class Reports(Repository):
    async def get(self, report_id: UUID) -> HiringIntelligenceReport | None:
        return await self.one(HiringIntelligenceReport, m.reports, report_id)

    async def list_for_run(self, run_id: UUID) -> tuple[HiringIntelligenceReport, ...]:
        t = m.reports
        return await self.many(
            HiringIntelligenceReport,
            select(t.c.payload)
            .where(
                t.c.run_id == run_id,
            )
            .order_by(t.c.created_at, t.c.id),
        )

    async def append(self, report: HiringIntelligenceReport) -> None:
        report = decode(HiringIntelligenceReport, report)
        for route in report.recruitment_routes:
            if route != await self.one(
                RecruitmentRoute, m.recruitment_routes, route.id
            ):
                raise IntegrityConstraintError()
        for obs in report.verification:
            if obs != await self.one(
                VerificationResult, m.verification_results, obs.id
            ):
                raise IntegrityConstraintError()
        for ref in report.evidence:
            await self.require_evidence(ref)
        for link in report.hiring_relationships:
            for ref in link.evidence:
                await self.require_evidence(
                    ref, supported=link.responsibility.value.startswith("confirmed_")
                )
        await self.append_row(
            m.reports,
            report.id,
            report,
            run_id=report.run_id,
            job_id=report.job.id if report.job else None,
            company_id=report.company.id if report.company else None,
            status=report.status,
            created_at=report.created_at,
            estimated_cost=report.usage.estimated_cost,
        )
        for ref in report.evidence:
            await self.append_row(
                m.report_evidence,
                uuid4(),
                ref,
                report_id=report.id,
                record_id=ref.record_id,
            )
        for route in report.recruitment_routes:
            await self.append_row(
                m.report_recruitment_routes,
                uuid4(),
                route,
                report_id=report.id,
                route_id=route.id,
            )
        for relationship in report.hiring_relationships:
            refs = relationship.evidence
            primary = next(
                (r for r in refs if r.job_id == relationship.job_id),
                refs[0] if refs else None,
            )
            await self.append_row(
                m.hiring_relationships,
                uuid4(),
                relationship,
                report_id=report.id,
                route_id=relationship.route_id,
                job_id=relationship.job_id,
                evidence_id=primary.record_id if primary else None,
                responsibility=relationship.responsibility,
            )


class Drafts(Repository):
    async def get(self, draft_id: UUID) -> OutreachDraft | None:
        return await self.one(OutreachDraft, m.outreach_drafts, draft_id)

    async def create(self, draft: OutreachDraft) -> None:
        draft = decode(OutreachDraft, draft)
        route = draft.recruitment_route
        if route and route != await self.one(
            RecruitmentRoute, m.recruitment_routes, route.id
        ):
            raise IntegrityConstraintError()
        await self.append_row(
            m.outreach_drafts,
            draft.id,
            draft,
            job_id=draft.job_id,
            report_id=draft.report_id,
            route_id=route.id if route else None,
            revision=draft.revision,
            status=draft.status,
        )
        await self.record_revision(
            DraftRevision(
                draft_id=draft.id,
                revision=draft.revision,
                subject=draft.subject,
                body=draft.body,
                revised_at=draft.updated_at,
            )
        )

    async def record_revision(self, revision: DraftRevision) -> None:
        await self.append_row(
            m.draft_revisions,
            uuid4(),
            revision,
            draft_id=revision.draft_id,
            revision=revision.revision,
        )

    async def append_revision(self, revision: DraftRevision) -> None:
        t = m.outreach_drafts
        current = await self.one(OutreachDraft, t, revision.draft_id, lock=True)
        if current is None:
            raise ResourceNotFoundError()
        if (
            revision.revision != current.revision + 1
            or revision.revised_at < current.updated_at
            or current.status == DraftStatus.ARCHIVED
        ):
            raise ConcurrencyConflictError()
        updated = decode(
            OutreachDraft,
            current.model_dump()
            | {
                "revision": revision.revision,
                "subject": revision.subject,
                "body": revision.body,
                "status": DraftStatus.EDITED,
                "updated_at": revision.revised_at,
            },
        )
        await self.record_revision(revision)
        await self.execute(
            update(t)
            .where(t.c.id == current.id)
            .values(
                payload=updated.model_dump(mode="json"),
                status=updated.status,
                revision=updated.revision,
            )
        )


class Applications(Repository):
    async def scope(self, user_id: UUID) -> None:
        await self.execute(
            select(func.set_config("hiring.application_owner", str(user_id), True))
        )

    async def list_for_user(self, user_id: UUID) -> tuple[ApplicationRecord, ...]:
        await self.scope(user_id)
        t = m.applications
        return await self.many(
            ApplicationRecord,
            select(t.c.payload)
            .where(
                t.c.user_id == user_id,
            )
            .order_by(t.c.id),
        )

    async def create(self, application: ApplicationRecord) -> None:
        await self.scope(application.user_id)
        await self.append_row(
            m.applications,
            application.id,
            application,
            user_id=application.user_id,
            job_id=application.job_id,
            status=application.status,
        )

    async def append_status_change(self, change: ApplicationStatusChange) -> None:
        await self.scope(change.actor_user_id)
        t = m.applications
        current = await self.one(ApplicationRecord, t, change.application_id, lock=True)
        if current is None or current.user_id != change.actor_user_id:
            raise ResourceNotFoundError()
        if (
            current.status != change.previous_status
            or change.changed_at < current.updated_at
        ):
            raise ConcurrencyConflictError()
        updated = decode(
            ApplicationRecord,
            current.model_dump()
            | {
                "status": change.status,
                "updated_at": change.changed_at,
            },
        )
        await self.append_row(
            m.application_events,
            uuid4(),
            change,
            application_id=current.id,
            changed_at=change.changed_at,
        )
        await self.execute(
            update(t)
            .where(t.c.id == current.id)
            .values(
                payload=updated.model_dump(mode="json"),
                status=updated.status,
            )
        )
