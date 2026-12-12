-- M16 review history and M17 versioned private knowledge.
create schema if not exists extensions;
create extension if not exists vector with schema extensions;

create table hiring.entity_merge_reviews (
    id uuid primary key,
    owner_id uuid not null,
    subject_id uuid not null,
    candidate_id uuid not null,
    reverses uuid unique references hiring.entity_merge_reviews(id),
    payload jsonb not null check (jsonb_typeof(payload) = 'object'),
    created_at timestamptz not null,
    check (subject_id <> candidate_id)
);
create index entity_merge_review_subject
    on hiring.entity_merge_reviews(owner_id, subject_id, created_at desc);
alter table hiring.entity_merge_reviews enable row level security;
create policy entity_review_owner on hiring.entity_merge_reviews to hiring_runtime
    using (owner_id::text = current_setting('hiring.review_owner', true))
    with check (owner_id::text = current_setting('hiring.review_owner', true));
grant select, insert on hiring.entity_merge_reviews to hiring_runtime;

create table hiring.knowledge_chunks (
    id uuid not null,
    owner_id uuid not null,
    document_id uuid not null references hiring.document_assets(id) on delete cascade,
    document_hash text not null check (document_hash ~ '^[a-f0-9]{64}$'),
    model text not null check (length(model) between 1 and 100),
    locator text not null,
    body text not null check (length(body) between 1 and 8000),
    tokens integer not null check (tokens between 1 and 512),
    index_budget integer not null check (index_budget > 0),
    indexed_at timestamptz not null default now(),
    embedding extensions.vector(384) not null,
    lexical tsvector generated always as (to_tsvector('simple'::regconfig, body)) stored,
    primary key (owner_id, id, model)
);
alter table hiring.knowledge_chunks enable row level security;
-- Requests are scoped to one explicit application owner by the backend.
create policy knowledge_runtime_only on hiring.knowledge_chunks
    to hiring_runtime
    using (owner_id::text = current_setting('hiring.knowledge_owner', true))
    with check (owner_id::text = current_setting('hiring.knowledge_owner', true));
create index knowledge_scope on hiring.knowledge_chunks(owner_id, model, document_id);
create index knowledge_lexical on hiring.knowledge_chunks using gin(lexical);
create index knowledge_cosine on hiring.knowledge_chunks using hnsw(embedding extensions.vector_cosine_ops);
grant usage on schema extensions to hiring_runtime;
grant select, insert, update, delete on hiring.knowledge_chunks to hiring_runtime;
