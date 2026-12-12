from uuid import uuid4

from pydantic import HttpUrl

from sdk.company.relevance import Relevance
from sdk.company.route_ranking import rank_routes
from sdk.core.enums import RecruitmentRouteType
from sdk.core.models.evidence import EvidenceReference
from sdk.core.models.recruitment import RecruitmentRoute


def test_mandated_portal_beats_vacancy_contact_and_rejects_unsupported_routes() -> None:
    company, job = uuid4(), uuid4()
    ref = EvidenceReference(record_id=uuid4(), source_id=uuid4(), job_id=job)
    portal, direct, ineligible = tuple(
        RecruitmentRoute(
            company_id=company,
            job_id=job,
            route_type=RecruitmentRouteType.OFFICIAL_APPLICATION,
            url=HttpUrl(f"https://example.org/{name}"),
            evidence=(ref,),
        )
        for name in ("apply", "team", "other")
    )
    assessments = (
        Relevance(
            route_id=portal.id,
            category="application_fallback",
            eligible=True,
            score=60,
            evidence=(ref,),
            explanation=("Official portal.",),
        ),
        Relevance(
            route_id=direct.id,
            category="direct_vacancy",
            eligible=True,
            score=90,
            evidence=(ref,),
            explanation=("Named vacancy route.",),
        ),
    )
    result = rank_routes(
        (ineligible, direct, portal),
        assessments,
        mandated_portals=frozenset({portal.id}),
    )
    assert [item.route_id for item in result.routes] == [portal.id, direct.id]
    assert result.excluded == (ineligible.id,)
