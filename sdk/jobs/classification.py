"""Versioned, evidence-linked deterministic role classification."""

import re
from typing import Literal
from uuid import UUID

from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference
from sdk.core.models.jobs import JobPosting

TAXONOMY_VERSION = "2026.12.1"

# Departments are stable identifiers. Parent functions express the hierarchy.
DEPARTMENTS = {
    "engineering": None,
    "software_development": "engineering",
    "cybersecurity": "engineering",
    "information_technology": "engineering",
    "data_science": "engineering",
    "artificial_intelligence": "engineering",
    "cloud_infrastructure": "information_technology",
    "devops": "cloud_infrastructure",
    "product_management": None,
    "research_and_development": "engineering",
    "quality_assurance": "engineering",
    "human_resources": None,
    "talent_acquisition": "human_resources",
    "sales": None,
    "marketing": None,
    "finance": None,
    "legal_and_compliance": None,
    "customer_success": None,
    "operations": None,
    "design": None,
    "other": None,
    "unknown": None,
}
ROLE_RULES = (
    ("frontend", "software_development", r"front[ -]?end"),
    ("backend", "software_development", r"back[ -]?end"),
    ("full_stack", "software_development", r"full[ -]?stack"),
    (
        "mobile",
        "software_development",
        r"mobile (?:engineer|developer)|android developer|ios developer",
    ),
    (
        "software_engineering",
        "software_development",
        r"software (?:development |design )?engineer",
    ),
    (
        "software_development",
        "software_development",
        r"\b(?:java|python|software) developer",
    ),
    ("devsecops", "cybersecurity", r"\bdevsecops\b"),
    ("devsecops", "devops", r"\bdevsecops\b"),
    ("ai_security_research", "cybersecurity", r"\bai security research"),
    ("ai_security_research", "artificial_intelligence", r"\bai security research"),
    ("platform_engineering", "engineering", r"platform engin"),
    ("systems_engineering", "engineering", r"systems engin"),
    ("soc_analysis", "cybersecurity", r"\bsoc analyst\b|security operations center"),
    ("security_operations", "cybersecurity", r"security operations"),
    ("incident_response", "cybersecurity", r"incident respon"),
    ("threat_intelligence", "cybersecurity", r"threat intelligence"),
    ("security_engineering", "cybersecurity", r"security engineer"),
    ("application_security", "cybersecurity", r"application security|\bappsec\b"),
    ("penetration_testing", "cybersecurity", r"penetration test|red team"),
    ("cloud_security", "cybersecurity", r"cloud security"),
    ("governance_risk_compliance", "cybersecurity", r"\bgrc\b|governance risk"),
    ("digital_forensics", "cybersecurity", r"digital forensic"),
    (
        "ai_engineering",
        "artificial_intelligence",
        r"\bai engineer|artificial intelligence engineer",
    ),
    (
        "machine_learning",
        "artificial_intelligence",
        r"machine learning engineer|\bml engineer",
    ),
    (
        "ai_research",
        "artificial_intelligence",
        r"ai research|machine learning research",
    ),
    ("mlops", "artificial_intelligence", r"\bmlops\b"),
    ("data_engineering", "data_science", r"data engineer"),
    ("data_analysis", "data_science", r"data analyst|data analysis"),
    ("data_science", "data_science", r"data scientist|data science"),
    ("devops", "devops", r"\bdevops\b"),
    ("site_reliability", "cloud_infrastructure", r"site reliability|\bsre\b"),
    ("network_engineering", "information_technology", r"network engineer"),
    ("cloud_engineering", "cloud_infrastructure", r"cloud engineer"),
    ("systems_administration", "information_technology", r"sysadmin|systems admin"),
    ("product", "product_management", r"product manager|product owner"),
    ("quality_assurance", "quality_assurance", r"quality assurance|\bqa engineer"),
    ("hr", "human_resources", r"human resources|\bhr manager"),
    ("talent_acquisition", "talent_acquisition", r"talent acquisition|\brecruiter\b"),
    ("sales", "sales", r"\bsales\b|account executive"),
    ("marketing", "marketing", r"\bmarketing\b"),
    ("finance", "finance", r"\bfinance\b|accountant"),
    ("legal", "legal_and_compliance", r"legal counsel|compliance officer"),
    ("customer_success", "customer_success", r"customer success"),
    ("operations", "operations", r"operations manager|operations analyst"),
    ("design", "design", r"product designer|ux designer|graphic designer"),
)
SENIORITIES = (
    ("graduate_trainee", r"graduate trainee"),
    ("intern", r"\bintern(?:ship)?\b"),
    ("apprentice", r"\bapprentice\b"),
    ("entry_level", r"entry[ -]level"),
    ("junior", r"\b(?:junior|jr)\b"),
    ("associate", r"\bassociate\b"),
    ("mid_level", r"mid[ -]level"),
    ("senior", r"\b(?:senior|sr)\b"),
    ("staff", r"\bstaff (?:software|engineer|scientist)"),
    ("principal", r"\bprincipal\b"),
    ("lead", r"\blead\b"),
    ("director", r"\bdirector\b"),
    ("executive", r"\bchief\b|\bceo\b|\bcto\b|\bcfo\b"),
)


class ClassificationEvidence(DomainModel):
    field: str
    matched_text: str
    references: tuple[EvidenceReference, ...] = ()


class RoleClassificationResult(DomainModel):
    job_id: UUID
    taxonomy_version: str = TAXONOMY_VERSION
    department: str = "unknown"
    role_family: str = "unknown"
    specializations: tuple[str, ...] = ()
    alternatives: tuple[str, ...] = ()
    seniority: str = "unknown"
    management_responsibility: bool | None = None
    source_grade: str | None = None
    method: Literal[
        "explicit_department", "title_rule", "responsibility_rule", "unknown"
    ]
    evidence: tuple[ClassificationEvidence, ...] = ()
    limitations: tuple[str, ...] = ()


def classify(
    job: JobPosting, citations: dict[str, tuple[EvidenceReference, ...]] | None = None
) -> RoleClassificationResult:
    citations = citations or {}
    explicit = re.sub(r"[^a-z0-9]+", "_", (job.department or "").lower()).strip("_")
    explicit = {
        "security_operations": "cybersecurity",
        "it": "information_technology",
        "software_engineering": "software_development",
        "qa": "quality_assurance",
        "hr": "human_resources",
        "legal": "legal_and_compliance",
    }.get(explicit, explicit)
    title = job.raw_title or job.title
    field = "title"
    matches = [
        (role, dept, match.group())
        for role, dept, rule in ROLE_RULES
        if (match := re.search(rule, title, re.I))
    ]
    if not matches and job.responsibilities:
        field = "responsibilities"
        matches = [
            (role, dept, match.group())
            for role, dept, rule in ROLE_RULES
            if (match := re.search(rule, job.responsibilities or "", re.I))
        ]
    if any(
        role not in {"software_development", "software_engineering"}
        and dept == "software_development"
        for role, dept, _ in matches
    ):
        matches = [
            item
            for item in matches
            if item[0] not in {"software_development", "software_engineering"}
        ]
    roles = tuple(dict.fromkeys(role for role, _, _ in matches))
    departments = tuple(dict.fromkeys(dept for _, dept, _ in matches))
    evidence = tuple(
        ClassificationEvidence(
            field=field, matched_text=hit, references=citations.get(field, ())
        )
        for _, _, hit in matches
    )
    method: Literal[
        "explicit_department", "title_rule", "responsibility_rule", "unknown"
    ]
    if explicit in DEPARTMENTS:
        department, method = explicit, "explicit_department"
        evidence += (
            ClassificationEvidence(
                field="department",
                matched_text=job.department or explicit,
                references=citations.get("department", ()),
            ),
        )
    elif len(departments) == 1:
        department, method = (
            departments[0],
            "title_rule" if field == "title" else "responsibility_rule",
        )
    else:
        department, method = "unknown", "unknown"
    seniority = next(
        (name for name, rule in SENIORITIES if re.search(rule, title, re.I)), "unknown"
    )
    if (
        seniority == "unknown"
        and re.search(r"\bmanager\b", title, re.I)
        and "product" not in roles
    ):
        seniority = "manager"
    management = bool(
        re.search(
            r"\bmanage (?:a team|direct reports)|people management\b",
            job.responsibilities or "",
            re.I,
        )
    )
    grade = re.search(r"\b(?:L[1-9]|SDE[- ](?:I{1,3}|IV)|Level [1-9])\b", title, re.I)
    limitations: tuple[str, ...] = ()
    if department == "unknown" or any(item != department for item in departments):
        limitations = (
            "Available signals are incomplete or span multiple departments.",
        )
    return RoleClassificationResult(
        job_id=job.id,
        department=department,
        role_family=roles[0] if len(roles) == 1 else "unknown",
        specializations=roles,
        alternatives=tuple(item for item in departments if item != department),
        seniority=seniority,
        management_responsibility=True if management else None,
        source_grade=grade.group() if grade else None,
        method=method,
        evidence=evidence,
        limitations=limitations,
    )
