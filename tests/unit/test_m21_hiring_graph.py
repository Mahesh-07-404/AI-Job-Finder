from uuid import uuid4

import pytest

from sdk.company.hiring_graph import GraphEdge, GraphNode, HiringGraph, reachable
from sdk.core.models.evidence import EvidenceReference


def test_traversal_is_bounded_and_conflicts_are_inert() -> None:
    job, employer, route = uuid4(), uuid4(), uuid4()
    proof = EvidenceReference(record_id=uuid4(), source_id=uuid4())
    graph = HiringGraph(
        vacancy_id=job,
        nodes=(
            GraphNode(id=job, kind="vacancy", label="Engineer"),
            GraphNode(id=employer, kind="company", label="Fiction"),
            GraphNode(id=route, kind="recruitment_route", label="Application"),
        ),
        edges=(
            GraphEdge(
                source=job,
                target=employer,
                relation="belongs_to",
                state="supported",
                evidence=(proof,),
            ),
            GraphEdge(
                source=employer,
                target=route,
                relation="company_route",
                state="conflicting",
                contradictions=(proof,),
            ),
        ),
    )
    assert [node.id for node in reachable(graph, 0)] == [job]
    assert [node.id for node in reachable(graph, 3)] == [job, employer]
    with pytest.raises(ValueError):
        GraphEdge(source=job, target=route, relation="vacancy_route", state="supported")
