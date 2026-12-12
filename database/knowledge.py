"""Owner-scoped PostgreSQL FTS and pgvector persistence."""

from uuid import UUID

from database.workflows import WorkflowRecords
from sdk.core.errors import RepositoryError
from sdk.research.knowledge import Chunk, vector_literal


async def replace_chunks(
    repo: WorkflowRecords,
    owner: UUID,
    document: UUID,
    model: str,
    chunks: tuple[Chunk, ...],
    vectors: tuple[tuple[float, ...], ...],
    index_budget: int,
) -> None:
    await repo.rows(
        "select set_config('hiring.knowledge_owner', :owner, true)", owner=str(owner)
    )
    if len(chunks) != len(vectors) or any(
        chunk.document_id != document for chunk in chunks
    ):
        raise ValueError("Chunk and embedding scopes differ.")
    await repo.rows(
        "select pg_advisory_xact_lock(hashtextextended(:key, 0))",
        key=f"knowledge:{owner}:{document}:{model}",
    )
    asset = await repo.rows(
        "select content_hash from hiring.document_assets where id=:doc "
        "and payload->>'owner_id'=:owner for key share",
        doc=document,
        owner=str(owner),
    )
    if not asset or any(
        chunk.document_hash != asset[0]["content_hash"] for chunk in chunks
    ):
        raise RepositoryError()
    await repo.rows(
        "delete from hiring.knowledge_chunks where owner_id=:owner "
        "and document_id=:doc and model=:model",
        owner=owner,
        doc=document,
        model=model,
    )
    for chunk, vector in zip(chunks, vectors, strict=True):
        await repo.rows(
            "insert into hiring.knowledge_chunks"
            "(id,owner_id,document_id,document_hash,locator,body,tokens,model,"
            "index_budget,embedding)"
            " "
            "values (:id,:owner,:doc,:hash,:locator,:body,:tokens,:model,:budget,"
            "cast(:vector as extensions.vector))",
            id=chunk.id,
            owner=owner,
            doc=document,
            hash=chunk.document_hash,
            locator=chunk.locator,
            body=chunk.text,
            tokens=chunk.tokens,
            model=model,
            vector=vector_literal(vector),
            budget=index_budget,
        )


async def retrieve_chunks(
    repo: WorkflowRecords,
    owner: UUID,
    model: str,
    query: str,
    vector: tuple[float, ...] | None,
    limit: int,
    retention_days: int = 30,
) -> tuple[Chunk, ...]:
    await repo.rows(
        "select set_config('hiring.knowledge_owner', :owner, true)", owner=str(owner)
    )
    scope = (
        "select id,document_id,document_hash,locator,body as text,tokens "
        "from hiring.knowledge_chunks where owner_id=:owner and model=:model "
        "and indexed_at >= now() - make_interval(days => :days) "
    )
    if vector is None:
        rows = await repo.rows(
            scope + "and lexical @@ websearch_to_tsquery('simple', :query) "
            "order by ts_rank_cd(lexical, websearch_to_tsquery('simple', :query)) "
            "desc, id limit :cap",
            owner=owner,
            model=model,
            query=query,
            cap=limit,
            days=retention_days,
        )
    else:
        rows = await repo.rows(
            scope + "and embedding operator(extensions.<=>) "
            "cast(:vector as extensions.vector) <= 0.75 "
            "order by embedding operator(extensions.<=>) "
            "cast(:vector as extensions.vector) "
            "limit :cap",
            owner=owner,
            model=model,
            vector=vector_literal(vector),
            cap=limit,
            days=retention_days,
        )
    return tuple(Chunk.model_validate(dict(row)) for row in rows)


async def indexed_count(
    repo: WorkflowRecords,
    owner: UUID,
    document: UUID,
    model: str,
    limit: int,
    retention_days: int,
) -> int:
    await repo.rows(
        "select set_config('hiring.knowledge_owner', :owner, true)", owner=str(owner)
    )
    rows = await repo.rows(
        "select count(*) as n from hiring.knowledge_chunks k "
        "join hiring.document_assets d "
        "on d.id=k.document_id and d.content_hash=k.document_hash "
        "where k.owner_id=:owner and k.document_id=:doc and k.model=:model "
        "and k.index_budget=:limit "
        "and k.indexed_at >= now() - make_interval(days => :days) "
        "and d.payload->>'owner_id'=:owner_text",
        owner=owner,
        doc=document,
        model=model,
        limit=limit,
        days=retention_days,
        owner_text=str(owner),
    )
    return int(rows[0]["n"])
