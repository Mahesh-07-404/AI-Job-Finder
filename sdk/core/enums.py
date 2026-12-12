"""Stable string values shared across SDK contracts."""

from enum import StrEnum


class Outcome(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    NOT_FOUND = "not_found"
    FAILURE = "failure"


class JobSource(StrEnum):
    CAREERS_SITE = "careers_site"
    ATS = "ats"
    JOB_BOARD = "job_board"
    USER_PROVIDED = "user_provided"
    UNKNOWN = "unknown"


class JobStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    EXPIRED = "expired"
    REMOVED = "removed"
    UNKNOWN = "unknown"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    TEMPORARY = "temporary"
    FREELANCE = "freelance"
    APPRENTICESHIP = "apprenticeship"
    UNKNOWN = "unknown"


class WorkplaceType(StrEnum):
    ONSITE = "onsite"
    HYBRID = "hybrid"
    REMOTE = "remote"
    UNKNOWN = "unknown"


class ResolutionStatus(StrEnum):
    CONFIRMED = "confirmed"
    POSSIBLE = "possible"
    UNKNOWN = "unknown"


class CompanyRelationshipType(StrEnum):
    PARENT = "parent"
    SUBSIDIARY = "subsidiary"
    RECRUITMENT_AGENCY = "recruitment_agency"


class RecruitmentRouteType(StrEnum):
    OFFICIAL_APPLICATION = "official_application"
    OFFICIAL_RECRUITMENT_FORM = "official_recruitment_form"
    RECRUITMENT_TEAM_EMAIL = "recruitment_team_email"
    DEPARTMENT_RECRUITMENT_CHANNEL = "department_recruitment_channel"
    VACANCY_DESIGNATED_CONTACT = "vacancy_designated_contact"


class RecruitmentResponsibility(StrEnum):
    CONFIRMED_VACANCY_RECRUITER = "confirmed_vacancy_recruiter"
    CONFIRMED_VACANCY_HIRING_MANAGER = "confirmed_vacancy_hiring_manager"
    DEPARTMENT_RECRUITMENT = "department_recruitment"
    GENERAL_RECRUITMENT_TEAM = "general_recruitment_team"
    OFFICIAL_APPLICATION_ROUTE = "official_application_route"
    UNKNOWN = "unknown"


class EvidenceStatus(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    CONFLICTING = "conflicting"
    STALE = "stale"
    UNKNOWN = "unknown"


class SourceType(StrEnum):
    OFFICIAL_SITE = "official_site"
    JOB_POSTING = "job_posting"
    PUBLIC_DOCUMENT = "public_document"
    USER_PROVIDED = "user_provided"
    AUTHORIZED_PROVIDER = "authorized_provider"
    OTHER = "other"


class SourcePermission(StrEnum):
    PERMITTED = "permitted"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


class ClaimCategory(StrEnum):
    JOB = "job"
    DOCUMENT = "document"
    COMPANY_IDENTITY = "company_identity"
    DOMAIN_OWNERSHIP = "domain_ownership"
    RECRUITMENT_ROUTE = "recruitment_route"
    HIRING_RESPONSIBILITY = "hiring_responsibility"
    CONTACT_OWNERSHIP = "contact_ownership"
    FRESHNESS = "freshness"


class DeliverabilityStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    ACCEPT_ALL = "accept_all"
    UNKNOWN = "unknown"
    NOT_CHECKED = "not_checked"
    PROVIDER_UNAVAILABLE = "provider_unavailable"


class ResearchState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ResearchStage(StrEnum):
    INPUT = "input"
    JOB_RESOLUTION = "job_resolution"
    COMPANY_RESOLUTION = "company_resolution"
    SOURCE_RESEARCH = "source_research"
    EVIDENCE = "evidence"
    VERIFICATION = "verification"
    REPORTING = "reporting"


class ReportStatus(StrEnum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    NOT_FOUND = "not_found"
    FAILED = "failed"


class DraftType(StrEnum):
    JOB_APPLICATION = "job_application"
    INTERNSHIP_INQUIRY = "internship_inquiry"
    REFERRAL_REQUEST = "referral_request"
    PROFESSIONAL_INTRODUCTION = "professional_introduction"
    FOLLOW_UP = "follow_up"
    PROFESSIONAL_DIRECT_MESSAGE = "professional_direct_message"


class DraftStatus(StrEnum):
    GENERATED = "generated"
    EDITED = "edited"
    EXPORTED = "exported"
    ARCHIVED = "archived"


class ApplicationStatus(StrEnum):
    SAVED = "saved"
    RESEARCH_COMPLETED = "research_completed"
    DRAFT_PREPARED = "draft_prepared"
    APPLIED_MANUALLY = "applied_manually"
    RESPONSE_RECEIVED = "response_received"
    INTERVIEW_SCHEDULED = "interview_scheduled"
    REJECTED = "rejected"
    OFFER_RECEIVED = "offer_received"
    WITHDRAWN = "withdrawn"
