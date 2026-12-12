"""Stable comparative ordering over eligibility-gated M20 assessments."""

from typing import Literal
from uuid import UUID

from sdk.company.relevance import Relevance
from sdk.core.models.base import DomainModel
from sdk.core.models.recruitment import RecruitmentRoute
from sdk.jobs.resolver import validate_url


class RankedRoute(DomainModel):
    route_id: UUID
    rank: int
    category: str
    score: int
    reason: Literal[
        "required_application_portal", "vacancy_scope", "eligible_relevance"
    ]


class Ranking(DomainModel):
    routes: tuple[RankedRoute, ...] = ()
    excluded: tuple[UUID, ...] = ()
    exclusion_reasons: dict[UUID, str] = {}
    status: Literal["ranked", "application_fallback", "not_found"]
    policy_version: str = "1"


def rank_routes(
    routes: tuple[RecruitmentRoute, ...],
    assessments: tuple[Relevance, ...],
    *,
    limit: int = 5,
    mandated_portals: frozenset[UUID] = frozenset(),
) -> Ranking:
    if not 1 <= limit <= 20:
        raise ValueError("Invalid route limit.")
    by_route = {item.route_id: item for item in assessments}
    candidates = []
    excluded = []
    reasons: dict[UUID, str] = {}
    for route in routes:
        assessment = by_route.get(route.id)
        if (
            not assessment
            or not assessment.eligible
            or assessment.score is None
            or not assessment.evidence
        ):
            excluded.append(route.id)
            reasons[route.id] = "Current evidence and relevance required."
            continue
        try:
            destination = (
                validate_url(str(route.url))
                if route.url
                else str(route.email).casefold()
            )
        except ValueError:
            excluded.append(route.id)
            continue
        if route.url and not destination.startswith("https://"):
            excluded.append(route.id)
            continue
        required = (
            route.id in mandated_portals
            and assessment.category == "application_fallback"
        )
        vacancy = assessment.category == "direct_vacancy"
        candidates.append(
            (
                not required,
                not vacancy,
                -assessment.score,
                str(route.id),
                route.id,
                destination,
                assessment.category,
            )
        )
    entries: list[RankedRoute] = []
    seen: set[str] = set()
    for (
        not_required,
        not_vacancy,
        negative_score,
        _,
        identifier,
        destination,
        category,
    ) in sorted(candidates):
        if destination in seen:
            excluded.append(identifier)
            reasons[identifier] = "Duplicate destination."
            continue
        seen.add(destination)
        if len(entries) >= limit:
            break
        entries.append(
            RankedRoute(
                route_id=identifier,
                rank=len(entries) + 1,
                category=category,
                score=-negative_score,
                reason="required_application_portal"
                if not not_required
                else "vacancy_scope"
                if not not_vacancy
                else "eligible_relevance",
            )
        )
    return Ranking(
        routes=tuple(entries),
        excluded=tuple(dict.fromkeys(excluded)),
        exclusion_reasons=reasons,
        status="not_found"
        if not entries
        else "application_fallback"
        if all(item.category == "application_fallback" for item in entries)
        else "ranked",
    )
