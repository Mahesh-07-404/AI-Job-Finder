"""Conservative career discovery, candidate evidence and draft contracts."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from sdk.core.enums import DraftType, EmploymentType, JobStatus, WorkplaceType
from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobPosting
from sdk.core.models.outreach import OutreachDraft
from sdk.core.models.profiles import CandidateProfile, JobPreferences

LOCAL_OWNER = UUID("84c8408b-1dc0-4d20-8ba2-8e04832795e8")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .+#/-]{0,39}\Z")


class CandidateRecord(DomainModel):
    profile: CandidateProfile
    consent: Literal[True]
    in_app_notifications: bool = False
    scheduled_discovery: bool = False


class SkillProposal(DomainModel):
    skill: str
    locator: str


class SkillReview(DomainModel):
    proposals: tuple[SkillProposal, ...]


class Match(DomainModel):
    job_id: UUID
    eligibility: Literal["unknown", "requirements_met", "review_required"]
    score: int | None = Field(default=None, ge=0, le=100)
    matched_skills: tuple[str, ...] = ()
    skill_gaps: tuple[str, ...] = ()
    preferred_skills: tuple[str, ...] = ()
    experience: Literal["unknown", "review_required"] = "unknown"
    declared_experience_days: int | None = Field(default=None, ge=0)


class DiscoveryResult(DomainModel):
    opportunities: tuple[UUID, ...] = ()


class CareerArtifact(DomainModel):
    profile_id: UUID
    kind: Literal["match", "draft", "resume_review", "discovery"]
    result: Match | OutreachDraft | SkillReview | DiscoveryResult


def discover(job: JobPosting, prefs: JobPreferences, now: datetime) -> bool:
    if job.status != JobStatus.OPEN or job.expires_at and job.expires_at <= now:
        return False
    title = job.title.casefold()
    if prefs.titles and not any(
        re.search(r"(?<!\w)" + re.escape(item.casefold()) + r"(?!\w)", title)
        for item in prefs.titles
    ):
        return False
    if prefs.workplace_types and (
        job.workplace_type == WorkplaceType.UNKNOWN
        or job.workplace_type not in prefs.workplace_types
    ):
        return False
    if prefs.employment_types and (
        job.employment_type == EmploymentType.UNKNOWN
        or job.employment_type not in prefs.employment_types
    ):
        return False
    observed = (*job.locations, *((job.location,) if job.location else ()))
    return not prefs.locations or any(
        all(
            not value or (getattr(actual, field) or "").casefold() == value.casefold()
            for field, value in wanted.model_dump().items()
        )
        and any(wanted.model_dump().values())
        for wanted in prefs.locations
        for actual in observed
    )


def propose_skills(sections: tuple[tuple[str, str], ...]) -> SkillReview:
    items: dict[str, SkillProposal] = {}
    for locator, text in sections[:100]:
        for line in text.splitlines()[:100]:
            label, sep, value = line.partition(":")
            if sep and label.strip().casefold() in {"skills", "technical skills"}:
                for name in value.split(",")[:30]:
                    skill = name.strip()
                    if TOKEN.fullmatch(skill):
                        items.setdefault(
                            skill.casefold(),
                            SkillProposal(skill=skill, locator=locator),
                        )
    return SkillReview(proposals=tuple(items.values())[:30])


def declared_days(profile: CandidateProfile) -> int | None:
    intervals = sorted(
        (item.started_on, item.ended_on)
        for item in profile.experience
        if item.started_on is not None and item.ended_on is not None
    )
    if not intervals:
        return None
    total = 0
    floor = intervals[0][0]
    for start, end in intervals:
        total += max(0, (end - max(start, floor)).days)
        floor = max(floor, end)
    return total


def _skill_score(matched: int, required: int) -> int | None:
    return round(100 * matched / required) if required else None


def rank_opportunities(
    jobs: list[JobPosting], profile: CandidateProfile
) -> tuple[UUID, ...]:
    skills = {skill.name.casefold() for skill in profile.skills}

    def rank(job: JobPosting) -> tuple[int, UUID]:
        required = {name.casefold() for name in job.requirements.skills}
        score = _skill_score(len(required & skills), len(required))
        return (1 if score is None else -score, job.id)

    return tuple(job.id for job in sorted(jobs, key=rank))


def match(job: JobPosting, profile: CandidateProfile) -> Match:
    skills = {skill.name.casefold() for skill in profile.skills}
    required = tuple(
        {name.casefold(): name for name in job.requirements.skills}.values()
    )
    found = tuple(name for name in required if name.casefold() in skills)
    gaps = tuple(name for name in required if name.casefold() not in skills)
    experience = job.requirements.minimum_experience_months
    review = bool(
        gaps or experience or job.requirements.maximum_experience_months is not None
    )
    return Match(
        job_id=job.id,
        eligibility="review_required"
        if review
        else "requirements_met"
        if required
        else "unknown",
        score=_skill_score(len(found), len(required)),
        declared_experience_days=declared_days(profile),
        matched_skills=found,
        skill_gaps=gaps,
        preferred_skills=tuple(
            name
            for name in job.requirements.preferred_skills
            if name.casefold() in skills
        ),
        experience="review_required"
        if experience or job.requirements.maximum_experience_months is not None
        else "unknown",
    )


type CareerDraftType = Literal[
    DraftType.JOB_APPLICATION,
    DraftType.INTERNSHIP_INQUIRY,
    DraftType.REFERRAL_REQUEST,
    DraftType.PROFESSIONAL_INTRODUCTION,
    DraftType.PROFESSIONAL_DIRECT_MESSAGE,
]


def draft(
    job: JobPosting,
    profile: CandidateProfile,
    now: datetime,
    identifier: UUID,
    draft_type: CareerDraftType = DraftType.JOB_APPLICATION,
) -> OutreachDraft:
    fit = match(job, profile)
    # Restrict factual claims to explicit candidate skills shared by the vacancy.
    skills = tuple(skill for skill in fit.matched_skills if TOKEN.fullmatch(skill))[:3]
    title = " ".join(job.title.split())[:180]
    opening = {
        DraftType.JOB_APPLICATION: f"I’m interested in the {title} role.",
        DraftType.INTERNSHIP_INQUIRY: f"Are there internships related to {title}?",
        DraftType.REFERRAL_REQUEST: f"Could you advise me on referrals for {title}?",
        DraftType.PROFESSIONAL_INTRODUCTION: f"I’d like to ask about {title}.",
        DraftType.PROFESSIONAL_DIRECT_MESSAGE: f"Could you share guidance on {title}?",
    }
    paragraphs = ["Hello,", opening[draft_type]]
    if skills:
        paragraphs.append("My relevant skills include " + ", ".join(skills) + ".")
    paragraphs.append("Thank you for your consideration.")
    return OutreachDraft(
        id=identifier,
        draft_type=draft_type,
        job_id=job.id,
        subject=f"Interest in the {title} role",
        body="\n\n".join(paragraphs),
        supporting_candidate_facts=skills,
        created_at=now,
        updated_at=now,
    )
