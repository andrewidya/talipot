from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from talipot.api.deps import get_current_auth
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.db.session import SessionLocal, get_db
from talipot.schemas.generated.models import (
    AllowedRole1,
    ErrorEnvelope,
    SearchRequest,
    SearchResponse,
    SearchResult,
)
from talipot.services.api_keys import require_effective_read
from talipot.services.auth import AuthenticatedSession
from talipot.services.retrieval import (
    RetrievalDependencyError,
    RetrievalError,
    RetrievalNotFoundError,
    RetrievalValidationError,
    search,
)

router = APIRouter(tags=["search"])
settings = get_settings()
_search_rate_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.retrieval_rate_limit_attempts,
    window_seconds=settings.retrieval_rate_limit_window_seconds,
)


@router.post(
    "/search",
    response_model=SearchResponse,
    operation_id="searchContent",
    responses={
        401: {"model": ErrorEnvelope},
        403: {"model": ErrorEnvelope},
        404: {"model": ErrorEnvelope},
        413: {"model": ErrorEnvelope},
        422: {"model": ErrorEnvelope},
        429: {"model": ErrorEnvelope},
        500: {"model": ErrorEnvelope},
        503: {"model": ErrorEnvelope},
    },
)
def search_endpoint(
    payload: SearchRequest,
    request: Request,
    authenticated: AuthenticatedSession = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SearchResponse:
    principal = authenticated.principal
    request.state.authenticated = authenticated
    request.state.db = db
    require_effective_read(principal)
    search_identity = (
        f"key:{principal.api_key_id}"
        if principal.is_api_key
        else f"user:{principal.user_id}"
    )
    retry_after = _search_rate_limiter.consume(
        [
            f"search:{principal.tenant_id}:{search_identity}",
            f"tenant:{principal.tenant_id}",
            f"search-key:{principal.api_key_id}"
            if principal.is_api_key
            else f"search-user:{principal.user_id}",
        ]
    )
    if retry_after is not None:
        raise AppError(
            "rate_limited",
            "Too many search requests. Try again later.",
            429,
            details=[{"field": "retry_after", "message": str(retry_after)}],
        )

    try:
        results, rerank_applied = search(
            db,
            principal=principal,
            query=payload.query,
            collection_ids=payload.collection_ids,
            top_k=payload.top_k or 8,
            rerank=payload.rerank is True,
            embedding_runtime=getattr(request.app.state, "embedding_runtime", None),
            reranker_runtime=getattr(request.app.state, "reranker_runtime", None),
            embedding_max_tokens=settings.embedding_max_tokens,
            reranker_batch_size=settings.reranker_batch_size,
        )
    except RetrievalValidationError as error:
        raise AppError(
            "validation_error",
            "Search request validation failed.",
            422,
            details=[{"field": "query", "message": str(error)}],
        ) from error
    except RetrievalNotFoundError as error:
        raise AppError(
            "not_found", "The requested collection was not found.", 404
        ) from error
    except RetrievalDependencyError as error:
        raise AppError(
            "service_unavailable",
            "Search dependencies are temporarily unavailable.",
            503,
        ) from error
    except RetrievalError as error:
        raise AppError(
            "service_unavailable",
            "Search could not be completed.",
            503,
        ) from error

    request.state.result_count = len(results)
    request.state.rerank_applied = rerank_applied
    return SearchResponse(
        results=[
            SearchResult(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                collection_id=result.collection_id,
                document_title=result.document_title,
                chunk_index=result.chunk_index,
                page_start=result.page_start,
                page_end=result.page_end,
                content=result.content,
                allowed_roles=[
                    AllowedRole1(root=role) for role in result.allowed_roles
                ],
                citation=result.citation,
                final_score=result.final_score,
                vector_score=result.vector_score,
                keyword_score=result.keyword_score,
                rrf_score=result.rrf_score,
                rerank_score=result.rerank_score,
            )
            for result in results
        ],
        rerank_applied=rerank_applied,
    )
