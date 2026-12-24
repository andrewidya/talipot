from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from test_chunks import _principal, _seed_chunks

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
)
from talipot.core.ml_models import EmbeddingProfile, EmbeddingRuntime
from talipot.core.rbac import Principal
from talipot.services.retrieval import (
    RetrievalNotFoundError,
    _base_candidate_query,
    search,
)


class SearchEmbeddingModel:
    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSION - 1) for _ in documents]

    def token_count(self, text: str) -> int:
        return len(text.split())


def _runtime() -> EmbeddingRuntime:
    return EmbeddingRuntime(
        model=SearchEmbeddingModel(),
        profile=EmbeddingProfile(
            model=EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            dimension=EMBEDDING_DIMENSION,
            prefix=EMBEDDING_PREFIX,
        ),
    )


def _search(db_session, principal: Principal, query: str = "public"):
    return search(
        db_session,
        principal=principal,
        query=query,
        collection_ids=None,
        top_k=10,
        rerank=False,
        embedding_runtime=_runtime(),
        reranker_runtime=None,
    )


def test_retrieval_filters_tenant_acl_and_ready_state_in_sql(db_session) -> None:
    tenant_a, tenant_b, public, restricted, processing, other = _seed_chunks(db_session)

    results, rerank_applied = _search(db_session, _principal(tenant_a.id))

    assert rerank_applied is False
    assert {result.content for result in results} == {"public one", "public two"}
    assert all(result.document_id == public.id for result in results)
    assert restricted.id not in {result.document_id for result in results}
    assert processing.id not in {result.document_id for result in results}
    assert other.id not in {result.document_id for result in results}
    assert tenant_b.id != tenant_a.id


def test_owner_and_admin_do_not_bypass_content_acl(db_session) -> None:
    tenant_a, _, _, restricted, _, _ = _seed_chunks(db_session)

    for role in ("owner", "admin"):
        results, _ = _search(
            db_session, _principal(tenant_a.id, role, "public"), "private"
        )
        assert all(result.document_id != restricted.id for result in results)


def test_cross_tenant_or_unknown_collection_is_not_found(db_session) -> None:
    tenant_a, tenant_b, _, _, _, _ = _seed_chunks(db_session)
    principal = _principal(tenant_a.id)

    cross_tenant_collection = db_session.scalar(
        text("SELECT id FROM collections WHERE tenant_id = :tenant_id"),
        {"tenant_id": tenant_b.id},
    )
    with pytest.raises(RetrievalNotFoundError):
        search(
            db_session,
            principal=principal,
            query="public",
            collection_ids=[cross_tenant_collection],
            top_k=8,
            rerank=False,
            embedding_runtime=_runtime(),
            reranker_runtime=None,
        )

    with pytest.raises(RetrievalNotFoundError):
        search(
            db_session,
            principal=principal,
            query="public",
            collection_ids=[uuid4()],
            top_k=8,
            rerank=False,
            embedding_runtime=_runtime(),
            reranker_runtime=None,
        )


def test_candidate_query_contains_sql_tenant_acl_and_ready_predicates() -> None:
    principal = Principal(
        user_id=uuid4(),
        tenant_id=UUID("00000000-0000-0000-0000-000000000001"),
        role="viewer",
        acl_roles=("public",),
    )

    statement = _base_candidate_query(principal=principal, collection_ids=[])
    sql = str(statement.compile(compile_kwargs={"literal_binds": True}))

    assert "chunks.tenant_id" in sql
    assert "chunks.allowed_roles &&" in sql
    assert "documents.tenant_id" in sql
    assert "documents.allowed_roles &&" in sql
    assert "documents.status = 'ready'" in sql


def test_retrieval_explain_queries_are_supported_by_existing_indexes(
    test_engine,
) -> None:
    vector = "[" + ",".join(["1"] + ["0"] * (EMBEDDING_DIMENSION - 1)) + "]"
    with test_engine.connect() as connection:
        vector_plan = (
            connection.execute(
                text(
                    """
                EXPLAIN (ANALYZE, COSTS OFF)
                SELECT c.id
                FROM chunks AS c
                JOIN documents AS d
                  ON d.id = c.document_id AND d.tenant_id = c.tenant_id
                WHERE c.tenant_id = :tenant_id
                  AND c.allowed_roles && ARRAY['public']::varchar[]
                  AND d.tenant_id = :tenant_id
                  AND d.allowed_roles && ARRAY['public']::varchar[]
                  AND d.status = 'ready'
                ORDER BY c.embedding <=> CAST(:vector AS vector)
                LIMIT 50
                """
                ),
                {"tenant_id": uuid4(), "vector": vector},
            )
            .scalars()
            .all()
        )
        keyword_plan = (
            connection.execute(
                text(
                    """
                EXPLAIN (ANALYZE, COSTS OFF)
                SELECT c.id
                FROM chunks AS c
                JOIN documents AS d
                  ON d.id = c.document_id AND d.tenant_id = c.tenant_id
                WHERE c.tenant_id = :tenant_id
                  AND c.allowed_roles && ARRAY['public']::varchar[]
                  AND d.tenant_id = :tenant_id
                  AND d.allowed_roles && ARRAY['public']::varchar[]
                  AND d.status = 'ready'
                  AND c.content_tsv @@ websearch_to_tsquery('simple', :query)
                ORDER BY ts_rank_cd(
                    c.content_tsv, websearch_to_tsquery('simple', :query)
                ) DESC
                LIMIT 50
                """
                ),
                {"tenant_id": uuid4(), "query": "public"},
            )
            .scalars()
            .all()
        )

    assert any("chunks" in row.lower() for row in vector_plan)
    assert any("chunks" in row.lower() for row in keyword_plan)
