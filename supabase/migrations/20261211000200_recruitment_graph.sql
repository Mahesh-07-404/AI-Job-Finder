-- Append-only, owner-scoped recruitment graph snapshots.
create table hiring.recruitment_graph_snapshots (
    id uuid primary key references hiring.workflow_runs(id),
    owner_id uuid not null,
    vacancy_id uuid not null references hiring.jobs(id),
    policy_version text not null,
    created_at timestamptz not null default now()
);
create index recruitment_graph_owner_vacancy
    on hiring.recruitment_graph_snapshots(owner_id, vacancy_id, created_at desc);
create table hiring.recruitment_graph_nodes (
    snapshot_id uuid not null references hiring.recruitment_graph_snapshots(id),
    id uuid not null,
    kind text not null,
    label text not null check (length(label) <= 200),
    primary key (snapshot_id, id)
);
create table hiring.recruitment_graph_edges (
    snapshot_id uuid not null,
    source_id uuid not null,
    target_id uuid not null,
    relation text not null,
    state text not null check (state in ('supported','unresolved','conflicting')),
    primary_evidence uuid references hiring.evidence_records(id),
    primary_contradiction uuid references hiring.evidence_records(id),
    primary key (snapshot_id, source_id, target_id, relation),
    foreign key (snapshot_id, source_id) references hiring.recruitment_graph_nodes(snapshot_id,id),
    foreign key (snapshot_id, target_id) references hiring.recruitment_graph_nodes(snapshot_id,id),
    check (source_id <> target_id),
    check (state <> 'supported' or (
        primary_evidence is not null and primary_contradiction is null
    )),
    check (state <> 'conflicting' or primary_contradiction is not null)
);
create table hiring.recruitment_graph_edge_evidence (
    snapshot_id uuid not null,
    source_id uuid not null,
    target_id uuid not null,
    relation text not null,
    evidence_id uuid not null references hiring.evidence_records(id),
    direction text not null check (direction in ('supports','contradicts')),
    primary key (snapshot_id, source_id, target_id, relation, evidence_id, direction),
    foreign key (snapshot_id, source_id, target_id, relation)
        references hiring.recruitment_graph_edges(snapshot_id,source_id,target_id,relation)
);
alter table hiring.recruitment_graph_edge_evidence enable row level security;
create policy recruitment_reference_owner on hiring.recruitment_graph_edge_evidence to hiring_runtime
    using (exists (select 1 from hiring.recruitment_graph_snapshots s where s.id=snapshot_id))
    with check (exists (select 1 from hiring.recruitment_graph_snapshots s where s.id=snapshot_id));
alter table hiring.recruitment_graph_snapshots enable row level security;
alter table hiring.recruitment_graph_nodes enable row level security;
alter table hiring.recruitment_graph_edges enable row level security;
create policy recruitment_snapshot_owner on hiring.recruitment_graph_snapshots to hiring_runtime
    using (owner_id::text = current_setting('hiring.graph_owner', true))
    with check (owner_id::text = current_setting('hiring.graph_owner', true));
create policy recruitment_node_owner on hiring.recruitment_graph_nodes to hiring_runtime
    using (exists (select 1 from hiring.recruitment_graph_snapshots s where s.id=snapshot_id))
    with check (exists (select 1 from hiring.recruitment_graph_snapshots s where s.id=snapshot_id));
create policy recruitment_edge_owner on hiring.recruitment_graph_edges to hiring_runtime
    using (exists (select 1 from hiring.recruitment_graph_snapshots s where s.id=snapshot_id))
    with check (exists (select 1 from hiring.recruitment_graph_snapshots s where s.id=snapshot_id));
grant select, insert on hiring.recruitment_graph_snapshots, hiring.recruitment_graph_nodes,
    hiring.recruitment_graph_edges, hiring.recruitment_graph_edge_evidence to hiring_runtime;
