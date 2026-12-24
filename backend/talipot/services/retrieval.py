from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from talipot.core.config import QUERY_EMBEDDING_PREFIX
from talipot.core.ml_models import EmbeddingRuntime, RerankerRuntime
from talipot.core.rbac import Principal
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document

MAX_QUERY_LENGTH = 2_000
MAX_COLLECTION_FILTERS = 20
VECTOR_CANDIDATE_POOL = 50
KEYWORD_CANDIDATE_POOL = 50
RERANK_POOL = 30
RRF_CONSTANT = 60

logger = logging.getLogger("talipot.retrieval")


class RetrievalError(RuntimeError):
    """Base error for safe retrieval failures."""


class RetrievalDependencyError(RetrievalError):
    """A required retrieval dependency is unavailable or failed safely."""


class RetrievalValidationError(RetrievalError):
    """A retrieval input violates a service-level bound."""


class RetrievalNotFoundError(RetrievalError):
    """A requested collection is not visible to the principal."""


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    chunk_id: UUID
    document_id: UUID
    collection_id: UUID
    document_title: str
    chunk_index: int
    page_start: int | None
    page_end: int | None
    content: str
    allowed_roles: list[str]
    citation: str
    final_score: float
    vector_score: float | None
    keyword_score: float | None
    rrf_score: float
    rerank_score: float | None


@dataclass(slots=True)
class _Candidate:
    chunk: Chunk
    document: Document
    collection: Collection
    vector_score: float | None = None
    keyword_score: float | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None


def embed_query(
    query: str,
    runtime: EmbeddingRuntime | None,
    *,
    max_tokens: int = 8_192,
) -> list[float]:
    normalized_query = query.strip()
    if not normalized_query or len(normalized_query) > MAX_QUERY_LENGTH:
        raise RetrievalValidationError("The search query is outside the allowed limit.")
    if runtime is None:
        raise RetrievalDependencyError("The embedding runtime is unavailable.")
    runtime.profile.validate()
    input_text = f"{QUERY_EMBEDDING_PREFIX}{normalized_query}"
    token_count = _count_tokens(runtime, input_text)
    if token_count > max_tokens:
        raise RetrievalValidationError("The search query exceeds the token limit.")
    try:
        vectors = list(runtime.model.embed([input_text], batch_size=1))
    except Exception as error:
        raise RetrievalDependencyError("Query embedding failed.") from error
    if len(vectors) != 1:
        raise RetrievalDependencyError("Query embedding failed.")
    vector = _as_float_vector(vectors[0])
    if len(vector) != runtime.profile.dimension or not all(
        math.isfinite(component) for component in vector
    ):
        raise RetrievalDependencyError("Query embedding returned an invalid vector.")
    return vector


def search(
    db: Session,
    *,
    principal: Principal,
    query: str,
    collection_ids: list[UUID] | None,
    top_k: int,
    rerank: bool,
    embedding_runtime: EmbeddingRuntime | None,
    reranker_runtime: RerankerRuntime | None,
    embedding_max_tokens: int = 8_192,
    reranker_batch_size: int = 16,
) -> tuple[list[RetrievalResult], bool]:
    _validate_search_bounds(query, collection_ids, top_k)
    selected_collections = _validate_collections(
        db, principal=principal, collection_ids=collection_ids or []
    )
    query_vector = embed_query(
        query, embedding_runtime, max_tokens=embedding_max_tokens
    )
    vector_rows = _vector_candidates(
        db,
        principal=principal,
        query_vector=query_vector,
        collection_ids=selected_collections,
    )
    keyword_rows = _keyword_candidates(
        db,
        principal=principal,
        query=query,
        collection_ids=selected_collections,
    )
    candidates = _fuse_candidates(vector_rows, keyword_rows)
    candidates.sort(key=_candidate_sort_key(False))
    rerank_applied = False
    if rerank and reranker_runtime is not None and candidates:
        rerank_candidates = _rerank_pool(candidates, top_k)
        rerank_applied = _apply_reranking(
            rerank_candidates,
            query=query.strip(),
            runtime=reranker_runtime,
            batch_size=reranker_batch_size,
        )
        if rerank_applied:
            candidates = rerank_candidates
    candidates.sort(key=_candidate_sort_key(rerank_applied))
    return [
        _map_result(candidate, rerank_applied=rerank_applied)
        for candidate in candidates[:top_k]
    ], rerank_applied


def _validate_search_bounds(
    query: str, collection_ids: list[UUID] | None, top_k: int
) -> None:
    if not 1 <= len(query.strip()) <= MAX_QUERY_LENGTH:
        raise RetrievalValidationError("The search query is outside the allowed limit.")
    if collection_ids is not None and (
        len(collection_ids) > MAX_COLLECTION_FILTERS
        or len(collection_ids) != len(set(collection_ids))
    ):
        raise RetrievalValidationError(
            "The collection filter is outside the allowed limit."
        )
    if not 1 <= top_k <= 50:
        raise RetrievalValidationError("top_k is outside the allowed limit.")


def _validate_collections(
    db: Session, *, principal: Principal, collection_ids: list[UUID]
) -> list[UUID]:
    if not collection_ids:
        return []
    visible_ids = set(
        db.scalars(
            select(Collection.id).where(
                Collection.tenant_id == principal.tenant_id,
                Collection.id.in_(collection_ids),
            )
        ).all()
    )
    if visible_ids != set(collection_ids):
        raise RetrievalNotFoundError("The requested collection was not found.")
    return collection_ids


def _candidate_conditions(
    *, principal: Principal, collection_ids: list[UUID]
) -> list[object]:
    conditions: list[object] = [
        Chunk.tenant_id == principal.tenant_id,
        Chunk.allowed_roles.overlap(list(principal.acl_roles)),
        Document.tenant_id == principal.tenant_id,
        Document.allowed_roles.overlap(list(principal.acl_roles)),
        Document.status == "ready",
    ]
    if collection_ids:
        conditions.append(Collection.tenant_id == principal.tenant_id)
        conditions.append(Collection.id.in_(collection_ids))
    return conditions


def _base_candidate_query(*, principal: Principal, collection_ids: list[UUID]):
    return (
        select(Chunk, Document, Collection)
        .join(
            Document,
            and_(
                Document.id == Chunk.document_id,
                Document.tenant_id == Chunk.tenant_id,
            ),
        )
        .join(
            Collection,
            and_(
                Collection.id == Document.collection_id,
                Collection.tenant_id == Document.tenant_id,
            ),
        )
        .where(
            *_candidate_conditions(principal=principal, collection_ids=collection_ids)
        )
    )


def _vector_candidates(
    db: Session,
    *,
    principal: Principal,
    query_vector: list[float],
    collection_ids: list[UUID],
) -> list[tuple[Chunk, Document, Collection, float]]:
    distance = Chunk.embedding.cosine_distance(query_vector).label("cosine_distance")
    statement = (
        _base_candidate_query(principal=principal, collection_ids=collection_ids)
        .add_columns(distance)
        .order_by(distance, Chunk.id)
        .limit(VECTOR_CANDIDATE_POOL)
    )
    try:
        return list(db.execute(statement).all())
    except Exception as error:
        raise RetrievalDependencyError("Vector retrieval failed.") from error


def _keyword_candidates(
    db: Session,
    *,
    principal: Principal,
    query: str,
    collection_ids: list[UUID],
) -> list[tuple[Chunk, Document, Collection, float]]:
    ts_query = func.websearch_to_tsquery("simple", query)
    rank = func.ts_rank_cd(Chunk.content_tsv, ts_query).label("keyword_rank")
    statement = (
        _base_candidate_query(principal=principal, collection_ids=collection_ids)
        .where(Chunk.content_tsv.op("@@")(ts_query))
        .add_columns(rank)
        .order_by(rank.desc(), Chunk.id)
        .limit(KEYWORD_CANDIDATE_POOL)
    )
    try:
        return list(db.execute(statement).all())
    except Exception as error:
        raise RetrievalDependencyError("Keyword retrieval failed.") from error


def _fuse_candidates(
    vector_rows: list[tuple[Chunk, Document, Collection, float]],
    keyword_rows: list[tuple[Chunk, Document, Collection, float]],
) -> list[_Candidate]:
    candidates: dict[UUID, _Candidate] = {}
    keyword_max = max((float(row[3]) for row in keyword_rows), default=0.0)
    for rank, (chunk, document, collection, distance) in enumerate(vector_rows, 1):
        candidate = candidates.setdefault(
            chunk.id, _Candidate(chunk=chunk, document=document, collection=collection)
        )
        candidate.vector_score = max(0.0, min(1.0, 1.0 - float(distance)))
        candidate.rrf_score += 1.0 / (RRF_CONSTANT + rank)
    for rank, (chunk, document, collection, raw_score) in enumerate(keyword_rows, 1):
        candidate = candidates.setdefault(
            chunk.id, _Candidate(chunk=chunk, document=document, collection=collection)
        )
        candidate.keyword_score = (
            max(0.0, min(1.0, float(raw_score) / keyword_max))
            if keyword_max > 0
            else 0.0
        )
        candidate.rrf_score += 1.0 / (RRF_CONSTANT + rank)
    return list(candidates.values())


def _apply_reranking(
    candidates: list[_Candidate],
    *,
    query: str,
    runtime: RerankerRuntime,
    batch_size: int,
) -> bool:
    try:
        documents = [candidate.chunk.content for candidate in candidates]
        scores = list(runtime.model.rerank(query, documents, batch_size=batch_size))
        if len(scores) != len(candidates):
            raise ValueError("reranker returned an incomplete result")
        for candidate, raw_score in zip(candidates, scores, strict=True):
            numeric_score = float(raw_score)
            if not math.isfinite(numeric_score):
                raise ValueError("reranker returned an invalid score")
            candidate.rerank_score = _sigmoid(numeric_score)
        return True
    except Exception:
        logger.warning("retrieval_rerank_failed code=inference_failure")
        return False


def _rerank_pool(candidates: list[_Candidate], top_k: int) -> list[_Candidate]:
    ordered_candidates = sorted(candidates, key=_candidate_sort_key(False))
    return ordered_candidates[: min(RERANK_POOL, top_k)]


def _candidate_sort_key(rerank_applied: bool):
    def sort_key(candidate: _Candidate) -> tuple[float, float, str, int, str]:
        primary_score = (
            candidate.rerank_score
            if rerank_applied and candidate.rerank_score is not None
            else candidate.rrf_score
        )
        return (
            -primary_score,
            -candidate.rrf_score,
            str(candidate.document.id),
            candidate.chunk.chunk_index,
            str(candidate.chunk.id),
        )

    return sort_key


def _map_result(candidate: _Candidate, *, rerank_applied: bool) -> RetrievalResult:
    rerank_score = candidate.rerank_score if rerank_applied else None
    final_score = rerank_score if rerank_score is not None else candidate.rrf_score
    return RetrievalResult(
        chunk_id=candidate.chunk.id,
        document_id=candidate.document.id,
        collection_id=candidate.collection.id,
        document_title=candidate.document.title,
        chunk_index=candidate.chunk.chunk_index,
        page_start=candidate.chunk.page_start,
        page_end=candidate.chunk.page_end,
        content=candidate.chunk.content,
        allowed_roles=list(candidate.chunk.allowed_roles),
        citation=f"document:{candidate.document.id}#chunk:{candidate.chunk.chunk_index}",
        final_score=final_score,
        vector_score=candidate.vector_score,
        keyword_score=candidate.keyword_score,
        rrf_score=candidate.rrf_score,
        rerank_score=rerank_score,
    )


def _count_tokens(runtime: EmbeddingRuntime, input_text: str) -> int:
    counter = getattr(runtime.model, "token_count", None)
    if not callable(counter):
        return len(input_text.split())
    try:
        return int(counter(input_text))
    except Exception as error:
        raise RetrievalDependencyError("Query tokenization failed.") from error


def _as_float_vector(vector: object) -> list[float]:
    values = vector.tolist() if hasattr(vector, "tolist") else vector
    try:
        return [float(component) for component in values]  # type: ignore[union-attr]
    except (TypeError, ValueError) as error:
        raise RetrievalDependencyError(
            "Query embedding returned an invalid vector."
        ) from error


def _sigmoid(value: float) -> float:
    if value >= 0:
        factor = math.exp(-value)
        return 1.0 / (1.0 + factor)
    factor = math.exp(value)
    return factor / (1.0 + factor)
