import hashlib
import json
import math
from types import SimpleNamespace
from typing import ClassVar
from uuid import uuid4

import pytest

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_PREFIX,
    EMBEDDING_REVISION,
    RERANKER_MODEL,
    RERANKER_REVISION,
    Settings,
)
from talipot.core.ml_models import (
    EmbeddingProfile,
    EmbeddingRuntime,
    RerankerProfile,
    RerankerRuntime,
    RerankerRuntimeError,
)
from talipot.services.retrieval import (
    MAX_QUERY_LENGTH,
    RetrievalDependencyError,
    RetrievalValidationError,
    _apply_reranking,
    _Candidate,
    _fuse_candidates,
    _rerank_pool,
    embed_query,
)


class FakeEmbeddingModel:
    def __init__(self, dimension: int = EMBEDDING_DIMENSION) -> None:
        self.dimension = dimension
        self.inputs: list[str] = []

    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        assert batch_size == 1
        self.inputs.extend(documents)
        return [[1.0] + [0.0] * (self.dimension - 1) for _ in documents]

    def token_count(self, text: str) -> int:
        return len(text.split())


class FailingEmbeddingModel(FakeEmbeddingModel):
    def embed(self, documents: list[str], batch_size: int) -> list[list[float]]:
        raise RuntimeError("private model details")


class FakeReranker:
    model_name = RERANKER_MODEL
    last_kwargs: ClassVar[dict[str, object]] = {}

    def __init__(self, **kwargs: object) -> None:
        type(self).last_kwargs = kwargs

    def rerank(self, query: str, documents: list[str], batch_size: int) -> list[float]:
        assert query == "query"
        assert batch_size == 4
        return [float(index) for index, _ in enumerate(documents)]


class FailingReranker(FakeReranker):
    def rerank(self, query: str, documents: list[str], batch_size: int) -> list[float]:
        raise RuntimeError("model path must not escape")


def _embedding_runtime(model: FakeEmbeddingModel | None = None) -> EmbeddingRuntime:
    return EmbeddingRuntime(
        model=model or FakeEmbeddingModel(),
        profile=EmbeddingProfile(
            model=EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            dimension=EMBEDDING_DIMENSION,
            prefix=EMBEDDING_PREFIX,
        ),
    )


def _reranker_runtime() -> RerankerRuntime:
    return RerankerRuntime(
        model=FakeReranker(),
        profile=RerankerProfile(
            model=RERANKER_MODEL,
            revision=RERANKER_REVISION,
            artifact_path=".data/models/bge-reranker-v2-m3-int8",
            manifest_path=".data/models/bge-reranker-v2-m3-int8/manifest.json",
        ),
    )


def _candidate(content: str, index: int) -> _Candidate:
    chunk = SimpleNamespace(
        id=uuid4(),
        chunk_index=index,
        page_start=None,
        page_end=None,
        content=content,
        allowed_roles=["public"],
    )
    document = SimpleNamespace(id=uuid4(), title="Document")
    collection = SimpleNamespace(id=uuid4())
    return _Candidate(chunk=chunk, document=document, collection=collection)


def test_query_embedding_uses_query_prefix_and_fixed_dimension() -> None:
    model = FakeEmbeddingModel()

    vector = embed_query("  incident response  ", _embedding_runtime(model))

    assert model.inputs == ["query: incident response"]
    assert len(vector) == EMBEDDING_DIMENSION
    assert vector[0] == 1.0


def test_query_embedding_rejects_bounds_and_unavailable_runtime() -> None:
    with pytest.raises(RetrievalValidationError):
        embed_query("x" * (MAX_QUERY_LENGTH + 1), _embedding_runtime())
    with pytest.raises(RetrievalDependencyError, match="unavailable"):
        embed_query("query", None)


def test_query_embedding_sanitizes_model_failure() -> None:
    with pytest.raises(
        RetrievalDependencyError, match="Query embedding failed"
    ) as error:
        embed_query("query", _embedding_runtime(FailingEmbeddingModel()))

    assert "private" not in str(error.value)


def test_hybrid_fusion_normalizes_scores_and_preserves_component_sources() -> None:
    vector_candidate = _candidate("vector", 0)
    keyword_candidate = _candidate("keyword", 1)
    shared_candidate = _candidate("shared", 2)
    shared_candidate_id = shared_candidate.chunk.id

    vector_rows = [
        (
            vector_candidate.chunk,
            vector_candidate.document,
            vector_candidate.collection,
            0.2,
        ),
        (
            shared_candidate.chunk,
            shared_candidate.document,
            shared_candidate.collection,
            0.5,
        ),
    ]
    keyword_rows = [
        (
            shared_candidate.chunk,
            shared_candidate.document,
            shared_candidate.collection,
            2.0,
        ),
        (
            keyword_candidate.chunk,
            keyword_candidate.document,
            keyword_candidate.collection,
            1.0,
        ),
    ]

    fused = _fuse_candidates(vector_rows, keyword_rows)
    by_id = {candidate.chunk.id: candidate for candidate in fused}

    assert by_id[vector_candidate.chunk.id].vector_score == pytest.approx(0.8)
    assert by_id[keyword_candidate.chunk.id].keyword_score == pytest.approx(0.5)
    assert by_id[shared_candidate_id].vector_score == pytest.approx(0.5)
    assert by_id[shared_candidate_id].keyword_score == pytest.approx(1.0)
    assert by_id[shared_candidate_id].rrf_score == pytest.approx(1 / 62 + 1 / 61)


def test_rerank_pool_uses_rrf_order_and_respects_depth() -> None:
    candidates = [
        _candidate("first", 0),
        _candidate("second", 1),
        _candidate("third", 2),
    ]
    candidates[0].rrf_score = 0.1
    candidates[1].rrf_score = 0.9
    candidates[2].rrf_score = 0.5

    pool = _rerank_pool(candidates, top_k=50)

    assert [candidate.rrf_score for candidate in pool] == [0.9, 0.5, 0.1]
    assert len(_rerank_pool(candidates, top_k=2)) == 2


def test_reranking_sigmoid_normalizes_scores() -> None:
    candidates = [_candidate("first", 0), _candidate("second", 1)]

    assert (
        _apply_reranking(
            candidates,
            query="query",
            runtime=_reranker_runtime(),
            batch_size=4,
        )
        is True
    )
    assert candidates[0].rerank_score == pytest.approx(0.5)
    assert candidates[1].rerank_score == pytest.approx(1 / (1 + math.exp(-1)))


def test_reranking_failure_falls_back_without_model_details() -> None:
    candidates = [_candidate("first", 0)]
    runtime = RerankerRuntime(
        model=FailingReranker(), profile=_reranker_runtime().profile
    )

    assert (
        _apply_reranking(candidates, query="query", runtime=runtime, batch_size=4)
        is False
    )
    assert candidates[0].rerank_score is None


def test_reranker_missing_artifacts_are_an_optional_unavailable_runtime(
    tmp_path,
) -> None:
    settings = Settings(
        reranker_artifact_path=str(tmp_path / "missing-model"),
        reranker_manifest_path=str(tmp_path / "missing-model" / "manifest.json"),
    )

    assert RerankerRuntime.load(settings, model_factory=FakeReranker) is None


def test_reranker_manifest_and_checksum_are_verified_before_loading(tmp_path) -> None:
    artifact_path = tmp_path / "reranker"
    artifact_path.mkdir()
    model_file = artifact_path / "onnx" / "model.onnx"
    model_file.parent.mkdir()
    model_file.write_bytes(b"pinned reranker")
    manifest_path = artifact_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "model": RERANKER_MODEL,
                "revision": RERANKER_REVISION,
                "files": {
                    "onnx/model.onnx": hashlib.sha256(
                        model_file.read_bytes()
                    ).hexdigest()
                },
            }
        )
    )
    settings = Settings(
        reranker_artifact_path=str(artifact_path),
        reranker_manifest_path=str(manifest_path),
    )

    runtime = RerankerRuntime.load(settings, model_factory=FakeReranker)

    assert runtime is not None
    assert runtime.profile.model == RERANKER_MODEL
    assert FakeReranker.last_kwargs["specific_model_path"] == str(
        artifact_path.resolve()
    )
    assert FakeReranker.last_kwargs["local_files_only"] is True


def test_reranker_checksum_mismatch_is_a_startup_failure(tmp_path) -> None:
    artifact_path = tmp_path / "reranker"
    artifact_path.mkdir()
    model_file = artifact_path / "model.onnx"
    model_file.write_bytes(b"actual")
    manifest_path = artifact_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "model": RERANKER_MODEL,
                "revision": RERANKER_REVISION,
                "files": {"model.onnx": "0" * 64},
            }
        )
    )
    settings = Settings(
        reranker_artifact_path=str(artifact_path),
        reranker_manifest_path=str(manifest_path),
    )

    with pytest.raises(RerankerRuntimeError, match="checksum"):
        RerankerRuntime.load(settings, model_factory=FakeReranker)
