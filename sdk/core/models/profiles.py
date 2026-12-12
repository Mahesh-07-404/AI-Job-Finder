"""Minimal user-supplied profile data for employment use cases."""

from datetime import date
from typing import Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from sdk.core.enums import EmploymentType, WorkplaceType
from sdk.core.models.base import DomainModel
from sdk.core.models.jobs import JobLocation
from sdk.core.validation import Count, Text


class CandidateSkill(DomainModel):
    name: Text
    experience_months: Count | None = None


class CandidateExperience(DomainModel):
    title: Text
    organization: Text | None = None
    started_on: date | None = None
    ended_on: date | None = None
    highlights: tuple[Text, ...] = ()

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.started_on and self.ended_on and self.ended_on < self.started_on:
            raise ValueError("Experience end cannot precede its start.")
        return self


class CandidateEducation(DomainModel):
    qualification: Text
    institution: Text | None = None
    area_of_study: Text | None = None


class JobPreferences(DomainModel):
    titles: tuple[Text, ...] = ()
    locations: tuple[JobLocation, ...] = ()
    workplace_types: tuple[WorkplaceType, ...] = ()
    employment_types: tuple[EmploymentType, ...] = ()


class CandidateProfile(DomainModel):
    id: UUID = Field(default_factory=uuid4)
    preferred_name: Text | None = None
    skills: tuple[CandidateSkill, ...] = ()
    experience: tuple[CandidateExperience, ...] = ()
    education: tuple[CandidateEducation, ...] = ()
    preferences: JobPreferences | None = None
