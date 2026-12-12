"""Persist validated recruitment graph snapshots under the workflow lease."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from database.repositories import Evidence
from database.workflows import WorkflowRecords
from sdk.company.hiring_graph import HiringGraph


async def save_graph(
    repo: WorkflowRecords, owner: UUID, snapshot: UUID, graph: HiringGraph
) -> None:
    await repo.rows(
        "select set_config('hiring.graph_owner', :owner, true)", owner=str(owner)
    )
    async with AsyncSession(bind=repo.connection) as session:
        evidence = Evidence(session)
        for edge in graph.edges:
            for ref in edge.evidence:
                await evidence.require_evidence(
                    ref, supported=edge.state == "supported"
                )
            for ref in edge.contradictions:
                await evidence.require_evidence(ref)
    await repo.rows(
        "insert into hiring.recruitment_graph_snapshots "
        "(id,owner_id,vacancy_id,policy_version) "
        "values (:id,:owner,:job,:version)",
        id=snapshot,
        owner=owner,
        job=graph.vacancy_id,
        version=graph.policy_version,
    )
    for node in graph.nodes:
        await repo.rows(
            "insert into hiring.recruitment_graph_nodes(snapshot_id,id,kind,label) "
            "values (:run,:id,:kind,:label)",
            run=snapshot,
            id=node.id,
            kind=node.kind,
            label=node.label,
        )
    for edge in graph.edges:
        await repo.rows(
            "insert into hiring.recruitment_graph_edges "
            "(snapshot_id,source_id,target_id,relation,state,primary_evidence,"
            "primary_contradiction) "
            "values (:run,:source,:target,:relation,:state,:primary,:contrary)",
            run=snapshot,
            source=edge.source,
            target=edge.target,
            relation=edge.relation,
            state=edge.state,
            primary=edge.evidence[0].record_id if edge.evidence else None,
            contrary=edge.contradictions[0].record_id if edge.contradictions else None,
        )

        for direction, refs in (
            ("supports", edge.evidence),
            ("contradicts", edge.contradictions),
        ):
            for ref in dict.fromkeys(refs):
                await repo.rows(
                    "insert into hiring.recruitment_graph_edge_evidence "
                    "(snapshot_id,source_id,target_id,relation,evidence_id,direction) "
                    "values (:run,:source,:target,:relation,:ref,:direction)",
                    run=snapshot,
                    source=edge.source,
                    target=edge.target,
                    relation=edge.relation,
                    ref=ref.record_id,
                    direction=direction,
                )
