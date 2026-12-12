import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import pytest
from pydantic import HttpUrl

from providers.jobs.public_ats import parse
from sdk.company.resolver import EmployerObservation, resolve_company
from sdk.core.enums import (
    ClaimCategory,
    CompanyRelationshipType,
    EvidenceStatus,
    ResolutionStatus,
    SourcePermission,
    SourceType,
)
from sdk.core.models.companies import CompanyIdentity, CompanyRelationship
from sdk.core.models.evidence import (
    EvidenceClaim,
    EvidenceRecord,
    EvidenceSource,
    SourcePolicy,
)
from sdk.jobs.extraction import extract
from sdk.jobs.normalization import normalize
from sdk.jobs.report import AnalysisInput
from sdk.jobs.resolver import InvalidJobURL, resolve, validate_url

DATA = (
    Path(__file__).resolve().parents[2]
    / "evaluations/fixtures/job_intelligence_m0710.json"
)
CASES = json.loads(DATA.read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 10, tzinfo=UTC)
JOB = "https://jobs.lever.co/example/a123"


def proof(host: str, role: str = "direct") -> EmployerObservation:
    uid = uuid5(NAMESPACE_URL, f"company:{host}:fictional labs")
    record = EvidenceRecord(
        source=EvidenceSource(
            url=HttpUrl(f"https://{host}/careers"),
            source_type=SourceType.OFFICIAL_SITE,
            retrieved_at=NOW,
            policy=SourcePolicy(permission=SourcePermission.PERMITTED),
        ),
        claim=EvidenceClaim(
            category=ClaimCategory.COMPANY_IDENTITY,
            subject_id=uid,
            statement=f"Fictional Labs hires for {JOB}",
        ),
        observed_at=NOW,
        status=EvidenceStatus.SUPPORTED,
        locator="careers:job",
    )
    relationships: tuple[CompanyRelationship, ...] = ()
    relationship_evidence: tuple[EvidenceRecord, ...] = ()
    if role == "subsidiary":
        parent = uuid5(NAMESPACE_URL, "synthetic-parent")
        proof_record = EvidenceRecord(
            source=record.source,
            claim=EvidenceClaim(
                category=ClaimCategory.COMPANY_IDENTITY,
                subject_id=uid,
                statement=f"parent relationship to {parent}",
            ),
            observed_at=NOW,
            status=EvidenceStatus.SUPPORTED,
            locator="corporate-structure:parent",
        )
        relationship_evidence = (proof_record,)
        relationships = (
            CompanyRelationship(
                related_company_id=parent,
                relationship=CompanyRelationshipType.PARENT,
                status=ResolutionStatus.CONFIRMED,
                evidence=(proof_record.reference(),),
            ),
        )
    return EmployerObservation.model_validate(
        dict(
            company_name="Fictional Labs",
            website=f"https://{host}",
            linked_job_url=JOB,
            evidence=record,
            role=role,
            relationships=relationships,
            relationship_evidence=relationship_evidence,
        )
    )


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_fictional_evaluation(case: dict[str, Any]) -> None:
    kind, expected = case["kind"], case["expected"]
    if kind == "invalid":
        with pytest.raises(InvalidJobURL):
            validate_url(case["url"])
        return
    if kind == "identity":
        scenario = case["evidence"]
        observations = {
            "agency": (proof("example.org", "agency"),),
            "subsidiary": (proof("example.org", "subsidiary"),),
            "conflicting": (proof("example.org"), proof("example.net")),
        }.get(scenario, ())
        candidates = tuple(
            CompanyIdentity(official_name="Fictional Labs") for _ in range(2)
        )
        result = resolve_company(
            None if scenario == "missing" else "Fictional Labs",
            JOB,
            observations=observations,
            existing=candidates if scenario == "ambiguous" else (),
        )
        assert result.state == expected["company"]
        if scenario == "subsidiary":
            assert result.employer and result.employer.relationships[0].evidence
        if scenario in {"conflicting", "ambiguous", "agency"}:
            assert result.employer is None
        return
    raw = {key: case[key] for key in ("description", "url") if key in case}
    if kind == "official":
        raw["url"] = "https://example.org/job"
    data = AnalysisInput.model_validate(raw)
    resolved = resolve(data, approved_careers_hosts=("example.org",))
    if kind == "official":
        body = (
            '<script type="application/ld+json">'
            + json.dumps({"@type": "JobPosting"} | case["posting"]).replace(
                "<", r"\u003c"
            )
            + "</script>"
        )
        extraction = extract(
            data, resolved, body=body, page_url=raw["url"], observed_at=NOW
        )
    elif kind == "ats":
        fields = parse(resolved.platform, case["payload"], resolved)
        extraction = extract(
            data, resolved, api_data=fields, page_url=raw["url"], observed_at=NOW
        )
    else:
        extraction = extract(data, resolved, observed_at=NOW)
    job = normalize(resolved, extraction)
    if kind == "duplicate":
        repeated = normalize(resolved, extract(data, resolved, observed_at=NOW))
        assert job and repeated and job.id == repeated.id
        return
    actual: dict[str, Any] = {
        "quality": extraction.outcome,
        "platform": resolved.platform,
        "id": resolved.external_job_id,
        "access": resolved.access,
    }
    if job:
        actual.update(
            title=job.title,
            employment=job.employment_type,
            status=job.status,
            remote=bool(job.remote_eligibility),
            fresher=job.requirements.fresher_eligible,
            salary=job.salary,
            locations=len(job.locations),
            skills=list(job.requirements.skills),
            description=job.description,
        )
    assert {key: actual[key] for key in expected} == expected
