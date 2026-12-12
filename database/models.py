"""Mappings for the Supabase migration. SQL remains the schema authority."""

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    Table,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import registry

mapper = registry(metadata=MetaData(schema="hiring"))


companies = Table(
    "companies",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("normalized_name", Text, nullable=False),
    Column("official_name", Text, nullable=True),
    Column("website", Text, nullable=True),
    Column("careers_url", Text, nullable=True),
)


@mapper.mapped
class CompaniesRow:
    __table__ = companies


company_domains = Table(
    "company_domains",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("company_id", Uuid, ForeignKey("hiring.companies.id"), nullable=False),
    Column("hostname", Text, nullable=False),
    Column("status", Text, nullable=False),
)


@mapper.mapped
class CompanyDomainsRow:
    __table__ = company_domains


jobs = Table(
    "jobs",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("company_id", Uuid, ForeignKey("hiring.companies.id"), nullable=True),
    Column("source", Text, nullable=False),
    Column("external_id", Text, nullable=True),
    Column("canonical_url", Text, nullable=True),
    Column("status", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("first_observed_at", DateTime(timezone=True), nullable=False),
    Column("last_verified_at", DateTime(timezone=True), nullable=True),
    Column("application_url", Text, nullable=True),
    Column("salary_min", Numeric, nullable=True),
    Column("salary_max", Numeric, nullable=True),
)


@mapper.mapped
class JobsRow:
    __table__ = jobs


job_versions = Table(
    "job_versions",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=False),
    Column("observed_at", DateTime(timezone=True), nullable=False),
)


@mapper.mapped
class JobVersionsRow:
    __table__ = job_versions


research_sources = Table(
    "research_sources",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("url", Text, nullable=True),
    Column("permission", Text, nullable=False),
    Column("retrieved_at", DateTime(timezone=True), nullable=False),
    Column("content_hash", Text, nullable=True),
)


@mapper.mapped
class ResearchSourcesRow:
    __table__ = research_sources


evidence_claims = Table(
    "evidence_claims",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("subject_id", Uuid, nullable=False),
    Column("category", Text, nullable=False),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=True),
)


@mapper.mapped
class EvidenceClaimsRow:
    __table__ = evidence_claims


evidence_records = Table(
    "evidence_records",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("claim_id", Uuid, ForeignKey("hiring.evidence_claims.id"), nullable=False),
    Column("source_id", Uuid, ForeignKey("hiring.research_sources.id"), nullable=False),
    Column("status", Text, nullable=False),
    Column("observed_at", DateTime(timezone=True), nullable=False),
    Column("locator", Text, nullable=True),
    Column("excerpt", Text, nullable=True),
)


@mapper.mapped
class EvidenceRecordsRow:
    __table__ = evidence_records


recruitment_routes = Table(
    "recruitment_routes",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("company_id", Uuid, ForeignKey("hiring.companies.id"), nullable=False),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=True),
    Column(
        "primary_evidence",
        Uuid,
        ForeignKey("hiring.evidence_records.id"),
        nullable=False,
    ),
    Column("route_type", Text, nullable=False),
    Column("email", Text, nullable=True),
    Column("url", Text, nullable=True),
)


@mapper.mapped
class RecruitmentRoutesRow:
    __table__ = recruitment_routes


verification_results = Table(
    "verification_results",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column(
        "route_id", Uuid, ForeignKey("hiring.recruitment_routes.id"), nullable=False
    ),
    Column("observed_at", DateTime(timezone=True), nullable=False),
    Column("provenance", Text, nullable=False),
    Column("ownership", Text, nullable=False),
    Column("relevance", Text, nullable=False),
    Column("freshness", Text, nullable=False),
    Column("deliverability", Text, nullable=False),
    Column("provider_id", Text, nullable=True),
)


@mapper.mapped
class VerificationResultsRow:
    __table__ = verification_results


research_runs = Table(
    "research_runs",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("state", Text, nullable=False),
    Column("idempotency_key", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("stage", Text, nullable=True),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("estimated_cost", Numeric, nullable=True),
)


@mapper.mapped
class ResearchRunsRow:
    __table__ = research_runs


reports = Table(
    "reports",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("run_id", Uuid, ForeignKey("hiring.research_runs.id"), nullable=False),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=True),
    Column("company_id", Uuid, ForeignKey("hiring.companies.id"), nullable=True),
    Column("status", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("estimated_cost", Numeric, nullable=True),
)


@mapper.mapped
class ReportsRow:
    __table__ = reports


report_evidence = Table(
    "report_evidence",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("report_id", Uuid, ForeignKey("hiring.reports.id"), nullable=False),
    Column("record_id", Uuid, ForeignKey("hiring.evidence_records.id"), nullable=False),
)


@mapper.mapped
class ReportEvidenceRow:
    __table__ = report_evidence


report_recruitment_routes = Table(
    "report_recruitment_routes",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("report_id", Uuid, ForeignKey("hiring.reports.id"), nullable=False),
    Column(
        "route_id", Uuid, ForeignKey("hiring.recruitment_routes.id"), nullable=False
    ),
)


@mapper.mapped
class ReportRecruitmentRoutesRow:
    __table__ = report_recruitment_routes


hiring_relationships = Table(
    "hiring_relationships",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("report_id", Uuid, ForeignKey("hiring.reports.id"), nullable=False),
    Column(
        "route_id", Uuid, ForeignKey("hiring.recruitment_routes.id"), nullable=False
    ),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=True),
    Column(
        "evidence_id", Uuid, ForeignKey("hiring.evidence_records.id"), nullable=True
    ),
    Column("responsibility", Text, nullable=False),
)


@mapper.mapped
class HiringRelationshipsRow:
    __table__ = hiring_relationships


outreach_drafts = Table(
    "outreach_drafts",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=True),
    Column("report_id", Uuid, ForeignKey("hiring.reports.id"), nullable=True),
    Column("route_id", Uuid, ForeignKey("hiring.recruitment_routes.id"), nullable=True),
    Column("revision", Integer, nullable=False),
    Column("status", Text, nullable=False),
)


@mapper.mapped
class OutreachDraftsRow:
    __table__ = outreach_drafts


draft_revisions = Table(
    "draft_revisions",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("draft_id", Uuid, ForeignKey("hiring.outreach_drafts.id"), nullable=False),
    Column("revision", Integer, nullable=False),
)


@mapper.mapped
class DraftRevisionsRow:
    __table__ = draft_revisions


applications = Table(
    "applications",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("user_id", Uuid, nullable=False),
    Column("job_id", Uuid, ForeignKey("hiring.jobs.id"), nullable=False),
    Column("status", Text, nullable=False),
)


@mapper.mapped
class ApplicationsRow:
    __table__ = applications


application_events = Table(
    "application_events",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column(
        "application_id", Uuid, ForeignKey("hiring.applications.id"), nullable=False
    ),
    Column("changed_at", DateTime(timezone=True), nullable=False),
)


@mapper.mapped
class ApplicationEventsRow:
    __table__ = application_events


document_assets = Table(
    "document_assets",
    mapper.metadata,
    Column("id", Uuid, primary_key=True),
    Column("payload", JSONB, nullable=False),
    Column("bucket", Text, nullable=False),
    Column("object_key", Text, nullable=False),
    Column("content_hash", Text, nullable=False),
    Column("size_bytes", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


@mapper.mapped
class DocumentAssetsRow:
    __table__ = document_assets
