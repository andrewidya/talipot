from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
)
from talipot.core.errors import AppError
from talipot.core.ml_models import EmbeddingProfile, EmbeddingRuntime
from talipot.core.rbac import Principal
from talipot.services.api_keys import (
    API_KEY_SCOPE_READ,
    parse_api_key,
    require_effective_read,
    revoke_key,
)
from talipot.services.embeddings import (
    EmbeddingDimensionError,
    EmbeddingResourceLimitError,
)
from talipot.services.ingestion import (
    classify_failure,
    complete_ingestion_job,
    fail_ingestion_job,
    finalize_ingestion,
    reclaim_stale_jobs,
    renew_job_lease,
)
from talipot.services.parsers import ParserError
from talipot.services.retrieval import (
    RetrievalDependencyError,
    RetrievalNotFoundError,
    RetrievalValidationError,
    _apply_reranking,
    _Candidate,
    embed_query,
    search,
)


class FailingDatabase:
    def __init__(self) -> None:
        self.rollbacks = 0

    def execute(self, *_args, **_kwargs):
        raise RuntimeError("database unavailable")

    def rollback(self) -> None:
        self.rollbacks += 1


class QueryEmbeddingModel:
    def __init__(self, *, mode: str) -> None:
        self.mode = mode

    def token_count(self, _text: str) -> int:
        if self.mode == "token_failure":
            raise RuntimeError("tokenizer unavailable")
        if self.mode == "too_many_tokens":
            return 9_000
        return 1

    def embed(self, _documents: list[str], batch_size: int) -> list[list[float]]:
        if self.mode == "embed_failure":
            raise RuntimeError("model path unavailable")
        if self.mode == "wrong_count":
            return []
        if self.mode == "wrong_dimension":
            return [[1.0]]
        return [[1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)]


def _runtime(mode: str) -> EmbeddingRuntime:
    return EmbeddingRuntime(
        model=QueryEmbeddingModel(mode=mode),
        profile=EmbeddingProfile(
            model=EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            dimension=EMBEDDING_DIMENSION,
            prefix=EMBEDDING_PREFIX,
        ),
    )


def test_api_key_validation_and_scope_guard_paths(db_session, release_fixtures) -> None:
    for token in (
        "tlpt_short_secret",
        "tlpt_abcdefgh_!",
        "tlpt_abcdefgh_a",
    ):
        with pytest.raises(ValueError):
            parse_api_key(token)

    principal = SimpleNamespace(is_api_key=True, has_scope=lambda _scope: False)
    with pytest.raises(AppError) as error:
        require_effective_read(principal)
    assert error.value.status_code == 403

    fixture = release_fixtures["a"]
    with pytest.raises(AppError) as missing:
        revoke_key(db_session, tenant_id=fixture.tenant.id, key_id=uuid4())
    assert missing.value.status_code == 404
    assert API_KEY_SCOPE_READ == "read"


def test_failure_classification_covers_dependency_boundaries() -> None:
    assert classify_failure(AppError("resource_limit", "private", 422)).code == (
        "resource_limit"
    )
    assert classify_failure(AppError("storage_unavailable", "private", 503)).retryable
    assert classify_failure(EmbeddingDimensionError("private")).code == (
        "embedding_dimension"
    )
    assert classify_failure(EmbeddingResourceLimitError("private")).code == (
        "resource_limit"
    )
    assert classify_failure(ParserError("unknown", "private", 500)).code == (
        "parser_malformed"
    )
    assert classify_failure(RuntimeError("private")).code == "processing_failed"


@pytest.mark.parametrize(
    "operation",
    ["reclaim", "renew", "complete", "fail", "finalize"],
)
def test_ingestion_database_failures_rollback(operation: str) -> None:
    database = FailingDatabase()
    job_id = uuid4()
    lease_token = uuid4()
    now = datetime.now(UTC)
    with pytest.raises(RuntimeError, match="database unavailable"):
        if operation == "reclaim":
            reclaim_stale_jobs(
                database,
                stale_timeout_seconds=1,
                max_attempts=2,
                now=now,
            )
        elif operation == "renew":
            renew_job_lease(
                database,
                job_id=job_id,
                lease_token=lease_token,
                lease_seconds=1,
                now=now,
            )
        elif operation == "complete":
            complete_ingestion_job(
                database,
                job_id=job_id,
                lease_token=lease_token,
                now=now,
            )
        elif operation == "fail":
            fail_ingestion_job(
                database,
                job_id=job_id,
                lease_token=lease_token,
                error=RuntimeError("private"),
                max_attempts=2,
                retry_base_seconds=1,
                retry_max_seconds=2,
                now=now,
            )
        else:
            finalize_ingestion(
                database,
                job_id=job_id,
                lease_token=lease_token,
                chunks=[],
                parser_version="test",
                chunker_version="test",
                embedding_model=EMBEDDING_MODEL,
                embedding_revision=EMBEDDING_REVISION,
                embedding_dimension=EMBEDDING_DIMENSION,
                embedding_prefix=EMBEDDING_PREFIX,
                now=now,
            )
    assert database.rollbacks == 1


def test_retrieval_dependency_and_rerank_failures_are_stable(
    db_session, release_fixtures
) -> None:
    with pytest.raises(RetrievalValidationError):
        embed_query("", _runtime("ok"))
    with pytest.raises(RetrievalValidationError):
        search(
            db_session,
            principal=Principal(
                user_id=None,
                tenant_id=release_fixtures["a"].tenant.id,
                role="owner",
                acl_roles=("public",),
            ),
            query="query",
            collection_ids=None,
            top_k=0,
            rerank=False,
            embedding_runtime=_runtime("ok"),
            reranker_runtime=None,
        )
    with pytest.raises(RetrievalDependencyError):
        embed_query("query", None)
    with pytest.raises(RetrievalValidationError):
        embed_query("query", _runtime("too_many_tokens"))
    with pytest.raises(RetrievalDependencyError, match="tokenization"):
        embed_query("query", _runtime("token_failure"))
    with pytest.raises(RetrievalDependencyError, match="embedding"):
        embed_query("query", _runtime("embed_failure"))
    with pytest.raises(RetrievalDependencyError, match="embedding"):
        embed_query("query", _runtime("wrong_count"))
    with pytest.raises(RetrievalDependencyError, match="invalid vector"):
        embed_query("query", _runtime("wrong_dimension"))

    fixture = release_fixtures["a"]
    principal = Principal(
        user_id=None,
        tenant_id=fixture.tenant.id,
        role="owner",
        acl_roles=("public",),
    )
    with pytest.raises(RetrievalNotFoundError):
        search(
            db_session,
            principal=principal,
            query="release",
            collection_ids=[release_fixtures["b"].collections[0].id],
            top_k=20,
            rerank=False,
            embedding_runtime=_runtime("ok"),
            reranker_runtime=None,
        )

    candidate = _Candidate(
        chunk=SimpleNamespace(content="synthetic"),
        document=SimpleNamespace(),
        collection=SimpleNamespace(),
    )
    failing_reranker = SimpleNamespace(
        model=SimpleNamespace(
            rerank=lambda *_args, **_kwargs: (_ for _ in ()).throw(
                RuntimeError("private")
            )
        )
    )
    assert (
        _apply_reranking(
            [candidate],
            query="synthetic",
            runtime=failing_reranker,
            batch_size=1,
        )
        is False
    )
    successful_reranker = SimpleNamespace(
        model=SimpleNamespace(
            rerank=lambda _query, documents, batch_size: [1.0] * len(documents)
        )
    )
    assert (
        _apply_reranking(
            [candidate],
            query="synthetic",
            runtime=successful_reranker,
            batch_size=1,
        )
        is True
    )
    assert candidate.rerank_score is not None

    results, rerank_applied = search(
        db_session,
        principal=principal,
        query="release content",
        collection_ids=None,
        top_k=20,
        rerank=True,
        embedding_runtime=_runtime("ok"),
        reranker_runtime=successful_reranker,
    )
    assert results
    assert rerank_applied is True
