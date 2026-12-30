from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from time import perf_counter

import pytest
from sqlalchemy import func, literal_column, text

from performance.release_dataset import (
    CHUNK_COUNT,
    DOCUMENT_COUNT,
    TENANT_COUNT,
    generate_release_dataset,
)
from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
    RERANKER_MODEL,
    RERANKER_REVISION,
)
from talipot.core.ml_models import (
    EmbeddingProfile,
    EmbeddingRuntime,
    RerankerProfile,
    RerankerRuntime,
)
from talipot.core.rbac import Principal
from talipot.models.chunk import Chunk
from talipot.services.retrieval import (
    _base_candidate_query,
    search,
)


class PerformanceEmbeddingModel:
    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSION - 1) for _ in documents]

    def token_count(self, text: str) -> int:
        return len(text.split())


class PerformanceRerankerModel:
    def rerank(self, query: str, documents: list[str], batch_size: int) -> list[float]:
        return [float(len(documents) - index) for index in range(len(documents))]


def _embedding_runtime() -> EmbeddingRuntime:
    return EmbeddingRuntime(
        model=PerformanceEmbeddingModel(),
        profile=EmbeddingProfile(
            model=EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            dimension=EMBEDDING_DIMENSION,
            prefix=EMBEDDING_PREFIX,
        ),
    )


def _reranker_runtime() -> RerankerRuntime:
    return RerankerRuntime(
        model=PerformanceRerankerModel(),
        profile=RerankerProfile(
            model=RERANKER_MODEL,
            revision=RERANKER_REVISION,
            artifact_path="",
            manifest_path="",
        ),
    )


def _principal(tenant_id, *, acl_roles: tuple[str, ...] = ("public", "eng")):
    return Principal(
        user_id=None,
        tenant_id=tenant_id,
        role="owner",
        acl_roles=acl_roles,
    )


def _p95(samples: list[float]) -> float:
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(len(ordered) * 0.95) - 1)]


def _measure_search(
    db_session, *, principal: Principal, rerank: bool, samples: int = 20
) -> tuple[float, int, bool]:
    embedding_runtime = _embedding_runtime()
    reranker_runtime = _reranker_runtime() if rerank else None
    for _ in range(3):
        search(
            db_session,
            principal=principal,
            query="release retrieval",
            collection_ids=None,
            top_k=20,
            rerank=rerank,
            embedding_runtime=embedding_runtime,
            reranker_runtime=reranker_runtime,
        )
    durations: list[float] = []
    result_count = 0
    rerank_applied = False
    for _ in range(samples):
        started = perf_counter()
        results, rerank_applied = search(
            db_session,
            principal=principal,
            query="release retrieval",
            collection_ids=None,
            top_k=20,
            rerank=rerank,
            embedding_runtime=embedding_runtime,
            reranker_runtime=reranker_runtime,
        )
        durations.append((perf_counter() - started) * 1000)
        result_count = len(results)
    return _p95(durations), result_count, rerank_applied


def _plan_summary(plan: dict) -> dict:
    nodes: list[dict] = []
    stack = [plan]
    while stack:
        node = stack.pop()
        filters = " ".join(
            str(node.get(key, "")) for key in ("Filter", "Index Cond", "Join Filter")
        ).lower()
        nodes.append(
            {
                "node_type": node.get("Node Type"),
                "relation": node.get("Relation Name"),
                "index": node.get("Index Name"),
                "has_tenant_predicate": "tenant_id" in filters,
                "has_acl_predicate": "allowed_roles" in filters,
            }
        )
        stack.extend(node.get("Plans", []))
    return {"nodes": nodes}


def _explain(db_session, statement) -> dict:
    compiled = statement.compile(
        dialect=db_session.get_bind().dialect,
        compile_kwargs={"literal_binds": True},
    )
    sql = re.sub(r"(ARRAY\[[^\]]*\])", r"\1::varchar[]", str(compiled))
    row = db_session.execute(
        text(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}")
    ).scalar_one()
    return _plan_summary(row[0]["Plan"])


@pytest.mark.performance
def test_release_retrieval_p95_and_sanitized_report(db_session) -> None:
    dataset = generate_release_dataset(db_session)
    assert len(dataset.tenant_ids) == TENANT_COUNT
    assert len(dataset.document_ids) == DOCUMENT_COUNT
    assert len(dataset.chunk_ids) == CHUNK_COUNT

    principal = _principal(dataset.tenant_ids[0])
    no_rerank_p95, no_rerank_count, no_rerank_applied = _measure_search(
        db_session, principal=principal, rerank=False
    )
    rerank_p95, rerank_count, rerank_applied = _measure_search(
        db_session, principal=principal, rerank=True
    )
    assert no_rerank_count == 20
    assert rerank_count == 20
    assert no_rerank_applied is False
    assert rerank_applied is True
    assert no_rerank_p95 <= 800
    assert rerank_p95 <= 1_500

    report = {
        "dataset": {
            "tenant_count": TENANT_COUNT,
            "document_count": DOCUMENT_COUNT,
            "chunk_count": CHUNK_COUNT,
        },
        "search": {
            "top_k": 20,
            "no_rerank_p95_ms": round(no_rerank_p95, 2),
            "rerank_p95_ms": round(rerank_p95, 2),
            "result_count": 20,
        },
    }
    report_path = Path(
        os.getenv("PERFORMANCE_REPORT_PATH", "test-results/release-retrieval.json")
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


@pytest.mark.performance
def test_release_query_plans_have_security_predicates_and_indexes(
    db_session,
) -> None:
    dataset = generate_release_dataset(db_session)
    principal = _principal(dataset.tenant_ids[0])
    query_vector = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
    distance = Chunk.embedding.cosine_distance(query_vector).label("distance")
    vector_statement = (
        _base_candidate_query(principal=principal, collection_ids=[])
        .add_columns(distance)
        .order_by(distance, Chunk.id)
        .limit(50)
    )
    ts_query = func.websearch_to_tsquery(
        literal_column("'simple'::regconfig"),
        literal_column("'release retrieval'"),
    )
    keyword_statement = (
        _base_candidate_query(principal=principal, collection_ids=[])
        .where(Chunk.content_tsv.op("@@")(ts_query))
        .add_columns(func.ts_rank_cd(Chunk.content_tsv, ts_query).label("rank"))
        .order_by(func.ts_rank_cd(Chunk.content_tsv, ts_query).desc(), Chunk.id)
        .limit(50)
    )
    selective_principal = _principal(dataset.tenant_ids[0], acl_roles=("eng",))
    acl_statement = _base_candidate_query(
        principal=selective_principal, collection_ids=[]
    ).limit(100)

    db_session.execute(text("SET LOCAL enable_seqscan = off"))
    summaries = {
        "vector": _explain(db_session, vector_statement),
        "keyword": _explain(db_session, keyword_statement),
        "acl": _explain(db_session, acl_statement),
    }
    for summary in summaries.values():
        assert any(node["has_tenant_predicate"] for node in summary["nodes"])
        assert any(node["has_acl_predicate"] for node in summary["nodes"])
        assert any(node["index"] for node in summary["nodes"])

    report_path = Path(
        os.getenv("PERFORMANCE_PLAN_REPORT_PATH", "test-results/release-plans.json")
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")
