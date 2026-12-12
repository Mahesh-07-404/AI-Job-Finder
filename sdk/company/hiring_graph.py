"""Bounded evidence-bearing graph projections over existing business records."""

from collections import deque
from typing import Literal, Self
from uuid import UUID

from pydantic import model_validator

from sdk.company.intelligence import CompanyProfile
from sdk.company.responsibility import Responsibility
from sdk.core.models.base import DomainModel
from sdk.core.models.evidence import EvidenceReference
from sdk.core.models.jobs import JobPosting
from sdk.core.models.recruitment import RecruitmentRoute

type NodeKind = Literal[
    "vacancy",
    "company",
    "department",
    "role_family",
    "recruitment_route",
    "parent_organization",
    "subsidiary",
    "authorized_agency",
    "evidence",
]
type Relation = Literal[
    "belongs_to",
    "associated_department",
    "role_family",
    "company_route",
    "vacancy_route",
    "application_route",
    "company_department",
    "parent_organization",
    "subsidiary",
    "authorized_agency",
]


class GraphNode(DomainModel):
    id: UUID
    kind: NodeKind
    label: str


class GraphEdge(DomainModel):
    source: UUID
    target: UUID
    relation: Relation
    state: Literal["supported", "unresolved", "conflicting"] = "unresolved"
    evidence: tuple[EvidenceReference, ...] = ()
    contradictions: tuple[EvidenceReference, ...] = ()

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        if (
            self.source == self.target
            or self.state == "supported"
            and (not self.evidence or self.contradictions)
        ):
            raise ValueError(
                "Supported edges require distinct endpoints and unopposed evidence."
            )
        if self.state == "conflicting" and not self.contradictions:
            raise ValueError("Conflicting edges require a contradiction reference.")
        return self


class HiringGraph(DomainModel):
    vacancy_id: UUID
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...] = ()
    policy_version: str = "1"

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        identifiers = {node.id for node in self.nodes}
        if len(identifiers) != len(self.nodes) or self.vacancy_id not in identifiers:
            raise ValueError(
                "Graph node identities must be unique and include the vacancy."
            )
        if len(self.nodes) > 100 or len(self.edges) > 200:
            raise ValueError("Graph capacity exceeded.")
        if any(
            edge.source not in identifiers or edge.target not in identifiers
            for edge in self.edges
        ):
            raise ValueError("Graph endpoints must be present.")
        if len(
            {(edge.source, edge.target, edge.relation) for edge in self.edges}
        ) != len(self.edges):
            raise ValueError("Duplicate graph relationship.")
        return self


def build(
    job: JobPosting,
    company: CompanyProfile | None,
    routes: tuple[RecruitmentRoute, ...],
    assessments: tuple[Responsibility, ...],
    *,
    employer_evidence: tuple[EvidenceReference, ...] = (),
    max_nodes: int = 100,
    extensions: tuple[tuple[GraphNode, GraphEdge], ...] = (),
) -> HiringGraph:
    nodes = [GraphNode(id=job.id, kind="vacancy", label=job.title[:200])]
    edges: list[GraphEdge] = []
    if company and company.company_id != job.id and max_nodes >= 2:
        nodes.append(
            GraphNode(
                id=company.company_id,
                kind="company",
                label=(
                    company.official_name or company.observed_name or "Unknown employer"
                )[:200],
            )
        )
        edges.append(
            GraphEdge(
                source=job.id,
                target=company.company_id,
                relation="belongs_to",
                state="supported" if employer_evidence else "unresolved",
                evidence=employer_evidence,
            )
        )
        by_route = {
            item.route_id: item for item in assessments if item.job_id == job.id
        }
        for route in routes:
            if len(nodes) >= max_nodes:
                break
            item = by_route.get(route.id)
            if (
                not item
                or route.company_id != company.company_id
                or route.id in {job.id, company.company_id}
            ):
                continue
            if not (item.eligible or item.contradictions):
                continue
            nodes.append(
                GraphNode(
                    id=route.id, kind="recruitment_route", label=route.route_type.value
                )
            )
            vacancy = item.vacancy_scoped or bool(
                item.contradictions and route.job_id == job.id
            )
            relation: Relation = (
                (
                    "application_route"
                    if item.role == "official_application"
                    else "vacancy_route"
                )
                if vacancy
                else "company_route"
            )
            edges.append(
                GraphEdge(
                    source=job.id if vacancy else company.company_id,
                    target=route.id,
                    relation=relation,
                    state="conflicting" if item.contradictions else "supported",
                    evidence=item.evidence,
                    contradictions=item.contradictions,
                )
            )
    existing = {node.id for node in nodes}
    for node, edge in extensions:
        if len(edges) >= 200 or edge.source not in existing or edge.target != node.id:
            continue
        if node.id not in existing:
            if len(nodes) >= max_nodes:
                continue
            nodes.append(node)
            existing.add(node.id)
        if not any(
            (other.source, other.target, other.relation)
            == (edge.source, edge.target, edge.relation)
            for other in edges
        ):
            edges.append(edge)
    return HiringGraph(vacancy_id=job.id, nodes=tuple(nodes), edges=tuple(edges))


def reachable(graph: HiringGraph, max_depth: int = 3) -> tuple[GraphNode, ...]:
    if not 0 <= max_depth <= 5:
        raise ValueError("Invalid traversal depth.")
    outgoing: dict[UUID, list[UUID]] = {}
    for edge in graph.edges:
        if edge.state == "supported":
            outgoing.setdefault(edge.source, []).append(edge.target)
    queue = deque([(graph.vacancy_id, 0)])
    visited = {graph.vacancy_id}
    while queue:
        current, depth = queue.popleft()
        if depth == max_depth:
            continue
        for neighbor in outgoing.get(current, []):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, depth + 1))
    return tuple(node for node in graph.nodes if node.id in visited)
