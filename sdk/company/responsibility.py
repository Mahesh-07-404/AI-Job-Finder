"""Evidence-gated recruitment roles on existing, published routes."""

from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from sdk.company.entity_resolution import permitted_record
from sdk.company.intelligence import CompanyProfile
from sdk.core.enums import (
    ClaimCategory,
    EvidenceStatus,
    RecruitmentRouteType,
    SourcePermission,
    SourceType,
)
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceRecord, EvidenceReference
from sdk.core.models.jobs import JobPosting
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.core.validation import UtcTimestamp
from sdk.jobs.resolver import validate_url

type Role = Literal[
    "vacancy_recruitment",
    "vacancy_hiring",
    "department_recruitment",
    "talent_acquisition",
    "hr_recruitment",
    "authorized_agency",
    "general_recruitment",
    "official_application",
    "unknown",
]
ROLE_PREFIXES: dict[str, Role] = {
    "Vacancy recruitment route": "vacancy_recruitment",
    "Vacancy hiring route": "vacancy_hiring",
    "Department recruitment route": "department_recruitment",
    "Talent acquisition route": "talent_acquisition",
    "HR recruitment route": "hr_recruitment",
    "Authorized agency recruitment route": "authorized_agency",
    "General recruitment route": "general_recruitment",
    "Official application URL": "official_application",
}


class Responsibility(DomainModel):
    job_id: UUID
    company_id: UUID
    route_id: UUID
    role: Role = "unknown"
    eligible: bool = False
    eligibility_blocked: bool = False
    vacancy_scoped: bool = False
    department_scoped: bool = False
    geography: Literal["unknown"] = "unknown"
    freshness: Literal["current", "unknown"] = "unknown"
    evidence: tuple[EvidenceReference, ...] = ()
    contradictions: tuple[EvidenceReference, ...] = ()
    limitations: tuple[str, ...] = ()
    assessed_at: UtcTimestamp
    policy_version: str = "1"


def assess_responsibility(
    job: JobPosting,
    company: CompanyProfile,
    route: RecruitmentRoute,
    records: tuple[EvidenceRecord, ...],
    now: datetime,
) -> Responsibility:
    result = Responsibility(
        job_id=job.id, company_id=route.company_id, route_id=route.id, assessed_at=now
    )
    if (
        job.company_id != company.company_id
        or route.company_id != company.company_id
        or company.status != "confirmed_scope"
        or not company.official_domains
    ):
        return result.model_copy(
            update={
                "eligibility_blocked": True,
                "limitations": ("Confirmed employer association is required.",),
            }
        )
    if (
        not route.url
        or route.email
        or route.route_type == RecruitmentRouteType.VACANCY_DESIGNATED_CONTACT
        or route.job_id not in {None, job.id}
    ):
        return result.model_copy(
            update={
                "eligibility_blocked": True,
                "limitations": ("Route is outside the supported published URL scope.",),
            }
        )
    try:
        destination = validate_url(str(route.url))
    except ValueError:
        return result.model_copy(
            update={
                "eligibility_blocked": True,
                "limitations": ("Unsafe recruitment destination.",),
            }
        )
    if not destination.startswith("https://"):
        return result.model_copy(
            update={
                "eligibility_blocked": True,
                "limitations": ("A public HTTPS route is required.",),
            }
        )
    valid: list[tuple[Role, EvidenceReference, bool]] = []
    contradictions: set[EvidenceReference] = set()
    for record in records:
        ref = record.reference()
        if (
            record.claim.category
            not in {
                ClaimCategory.RECRUITMENT_ROUTE,
                ClaimCategory.HIRING_RESPONSIBILITY,
            }
            or record.claim.subject_id != route.id
            or record.claim.job_id not in {None, job.id}
            or not record.source.url
            or not record.locator
            or record.source.source_type
            not in {SourceType.OFFICIAL_SITE, SourceType.JOB_POSTING}
            or urlsplit(str(record.source.url)).hostname not in company.official_domains
        ):
            continue
        prefix, _, url = record.claim.statement.partition(": ")
        role = ROLE_PREFIXES.get(prefix)
        if not role:
            continue
        try:
            same_route = validate_url(url) == destination
        except ValueError:
            continue
        if not same_route:
            continue
        if (
            record.status == EvidenceStatus.CONFLICTING
            and record.source.policy.permission == SourcePermission.PERMITTED
            and now - timedelta(days=30)
            <= record.source.retrieved_at
            <= record.observed_at
            <= now
            and (
                record.source.policy.retention_until is None
                or record.source.policy.retention_until > now
            )
        ):
            contradictions.add(ref)
            continue
        if ref not in route.evidence or not permitted_record(record, now, age_days=30):
            continue
        scoped = route.job_id == record.claim.job_id == job.id
        if role in {"vacancy_recruitment", "vacancy_hiring"} and not scoped:
            continue
        if role == "department_recruitment" and route.department_id is None:
            continue
        if urlsplit(
            destination
        ).hostname not in company.official_domains and role not in {
            "authorized_agency",
            "official_application",
        }:
            continue
        valid.append((role, ref, scoped))
    if contradictions or len({item[0] for item in valid}) > 1 or not valid:
        return result.model_copy(
            update={
                "contradictions": tuple(
                    sorted(contradictions, key=lambda item: str(item.record_id))
                ),
                "limitations": (
                    "No current evidence establishes this recruitment function.",
                ),
            }
        )
    selected = valid[0][0]
    return result.model_copy(
        update={
            "role": selected,
            "eligible": True,
            "evidence": tuple(dict.fromkeys(item[1] for item in valid)),
            "freshness": "current",
            "vacancy_scoped": any(item[2] for item in valid),
            "department_scoped": selected == "department_recruitment",
        }
    )
