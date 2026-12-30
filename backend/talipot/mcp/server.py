import json
import time
from collections.abc import Callable
from typing import Annotated, Any, cast
from uuid import UUID

from fastapi.responses import JSONResponse
from mcp import types
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.exceptions import MCPError
from pydantic import Field
from sqlalchemy.orm import Session

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.core.request_id import REQUEST_ID_HEADER
from talipot.db.session import SessionLocal
from talipot.services.api_keys import require_effective_read
from talipot.services.audit import record_event
from talipot.services.auth import get_authenticated_api_key
from talipot.services.chunks import list_chunks
from talipot.services.collections import list_collections as list_collections_service
from talipot.services.documents import get_document as get_document_service
from talipot.services.mcp import ingest_text as ingest_text_service
from talipot.services.retrieval import (
    RetrievalDependencyError,
    RetrievalError,
    RetrievalNotFoundError,
    RetrievalValidationError,
    search,
)

settings = get_settings()


class RagMcpServer(MCPServer):
    async def _handle_call_tool(self, ctx, params):
        context = Context(
            request_context=ctx,
            mcp_server=self,
            input_params=params,
            subscriptions=self._subscriptions,
        )
        try:
            return await self.call_tool(params.name, params.arguments or {}, context)
        except MCPError:
            raise
        except ToolError:
            self._record_protocol_error(ctx, params.name, "validation_error")
            request_id = _request_id_from_scope(ctx.request)
            return types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=json.dumps(
                            _error_payload(
                                "validation_error",
                                "MCP tool input is invalid.",
                                request_id,
                            )
                        ),
                    )
                ],
                is_error=True,
            )
        except Exception:
            self._record_protocol_error(ctx, params.name, "service_unavailable")
            request_id = _request_id_from_scope(ctx.request)
            return types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=json.dumps(
                            _error_payload(
                                "service_unavailable",
                                "The MCP service is temporarily unavailable.",
                                request_id,
                            )
                        ),
                    )
                ],
                is_error=True,
            )

    @staticmethod
    def _record_protocol_error(ctx, tool: str, code: str) -> None:
        state = getattr(ctx.request, "scope", {}).get("state", {})
        db = state.get("mcp_db")
        principal = state.get("mcp_principal")
        if db is None or principal is None:
            return
        try:
            record_event(
                db,
                tenant_id=principal.tenant_id,
                actor_type="api_key",
                actor_id=str(principal.api_key_id),
                action=f"mcp.{tool}",
                result="denied",
                request_id=_request_id_from_scope(ctx.request),
                resource_type="mcp_tool",
                resource_id=tool,
                metadata={"error_code": code},
            )
            db.commit()
        except Exception:
            db.rollback()


def _request_id_from_scope(request) -> str:
    return (
        getattr(request, "scope", {}).get("state", {}).get("request_id", "req_unknown")
    )


mcp = RagMcpServer(
    "Talipot RAG MCP",
    instructions=(
        "Tenant-scoped retrieval and ingestion backed by Talipot RAG REST services."
    ),
)
_mcp_rate_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.retrieval_rate_limit_attempts,
    window_seconds=settings.retrieval_rate_limit_window_seconds,
)


def _request_state(ctx: Context) -> tuple[dict[str, Any], str]:
    request = ctx.request_context.request
    scope = getattr(request, "scope", {})
    state = cast(dict[str, Any], scope.get("state", {}))
    return state, state.get("request_id", "req_unknown")


def _error_payload(code: str, message: str, request_id: str) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": [],
            "request_id": request_id,
        }
    }


def _result_count(result: Any) -> int | None:
    if isinstance(result, dict):
        for key in ("results", "items"):
            value = result.get(key)
            if isinstance(value, list):
                return len(value)
    return None


def _audit_tool(
    db: Session,
    *,
    principal,
    tool: str,
    result: str,
    request_id: str,
    latency_ms: int,
    result_count: int | None,
) -> None:
    metadata: dict[str, Any] = {"latency_ms": latency_ms}
    if result_count is not None:
        metadata["result_count"] = result_count
    record_event(
        db,
        tenant_id=principal.tenant_id,
        actor_type="api_key",
        actor_id=str(principal.api_key_id),
        action=f"mcp.{tool}",
        result=result,
        request_id=request_id,
        resource_type="mcp_tool",
        resource_id=tool,
        metadata=metadata,
    )


def _try_audit_tool(db: Session, **audit_kwargs: Any) -> bool:
    try:
        _audit_tool(db, **audit_kwargs)
    except Exception:
        db.rollback()
        return False
    return True


def _run_tool(
    ctx: Context,
    *,
    tool: str,
    operation: Callable[[Session, Any, str], dict[str, Any]],
) -> dict[str, Any]:
    state, request_id = _request_state(ctx)
    db = state["mcp_db"]
    principal = state["mcp_principal"]
    started = time.monotonic()
    retry_after = _mcp_rate_limiter.consume(
        [f"mcp:key:{principal.api_key_id}", f"mcp:tenant:{principal.tenant_id}"]
    )
    if retry_after is not None:
        result = _error_payload(
            "rate_limited", "Too many MCP requests. Try again later.", request_id
        )
        if _try_audit_tool(
            db,
            principal=principal,
            tool=tool,
            result="denied",
            request_id=request_id,
            latency_ms=int((time.monotonic() - started) * 1000),
            result_count=None,
        ):
            db.commit()
        return result
    try:
        result = operation(db, principal, request_id)
        if not _try_audit_tool(
            db,
            principal=principal,
            tool=tool,
            result="ok",
            request_id=request_id,
            latency_ms=int((time.monotonic() - started) * 1000),
            result_count=_result_count(result),
        ):
            return _error_payload(
                "service_unavailable",
                "The MCP service is temporarily unavailable.",
                request_id,
            )
        db.commit()
        return result
    except AppError as error:
        db.rollback()
        result = _error_payload(error.code, error.message, request_id)
        if _try_audit_tool(
            db,
            principal=principal,
            tool=tool,
            result="denied",
            request_id=request_id,
            latency_ms=int((time.monotonic() - started) * 1000),
            result_count=None,
        ):
            db.commit()
        return result
    except Exception:
        db.rollback()
        result = _error_payload(
            "service_unavailable",
            "The MCP service is temporarily unavailable.",
            request_id,
        )
        if _try_audit_tool(
            db,
            principal=principal,
            tool=tool,
            result="error",
            request_id=request_id,
            latency_ms=int((time.monotonic() - started) * 1000),
            result_count=None,
        ):
            db.commit()
        return result


@mcp.tool()
def search_knowledge(
    ctx: Context,
    query: Annotated[str, Field(min_length=1, max_length=2000)],
    collection_ids: list[UUID] | None = None,
    top_k: Annotated[int, Field(ge=1, le=50)] = 8,
    rerank: bool = False,
) -> dict[str, Any]:
    """Search tenant- and ACL-authorized ready document chunks."""

    def operation(db: Session, principal, request_id: str) -> dict[str, Any]:
        require_effective_read(principal)
        state, _ = _request_state(ctx)
        runtime = state.get("embedding_runtime")
        reranker = state.get("reranker_runtime")
        try:
            results, rerank_applied = search(
                db,
                principal=principal,
                query=query,
                collection_ids=collection_ids or [],
                top_k=top_k,
                rerank=rerank,
                embedding_runtime=runtime,
                reranker_runtime=reranker,
                embedding_max_tokens=settings.embedding_max_tokens,
                reranker_batch_size=settings.reranker_batch_size,
            )
        except RetrievalValidationError as error:
            raise AppError("validation_error", str(error), 422) from error
        except RetrievalNotFoundError as error:
            raise AppError(
                "not_found", "The requested collection was not found.", 404
            ) from error
        except (RetrievalDependencyError, RetrievalError) as error:
            raise AppError(
                "service_unavailable", "Search could not be completed.", 503
            ) from error
        return {
            "results": [
                {
                    "chunk_id": str(item.chunk_id),
                    "document_id": str(item.document_id),
                    "collection_id": str(item.collection_id),
                    "document_title": item.document_title,
                    "chunk_index": item.chunk_index,
                    "page_start": item.page_start,
                    "page_end": item.page_end,
                    "content": item.content,
                    "allowed_roles": item.allowed_roles,
                    "citation": item.citation,
                    "final_score": item.final_score,
                    "vector_score": item.vector_score,
                    "keyword_score": item.keyword_score,
                    "rrf_score": item.rrf_score,
                    "rerank_score": item.rerank_score,
                }
                for item in results
            ],
            "rerank_applied": rerank_applied,
        }

    return _run_tool(ctx, tool="search_knowledge", operation=operation)


@mcp.tool()
def get_document(
    ctx: Context,
    document_id: UUID,
    cursor: str | None = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
) -> dict[str, Any]:
    """Get visible document metadata and cursor-paginated chunks."""

    def operation(db: Session, principal, request_id: str) -> dict[str, Any]:
        document = get_document_service(
            db, principal=principal, document_id=document_id
        )
        chunks, next_cursor = list_chunks(
            db, principal=principal, document_id=document_id, limit=limit, cursor=cursor
        )
        return {
            "document": {
                "id": str(document.id),
                "collection_id": str(document.collection_id),
                "title": document.title,
                "original_filename": document.original_filename,
                "mime_type": document.mime_type,
                "size_bytes": document.size_bytes,
                "content_hash": document.content_hash,
                "status": document.status,
                "allowed_roles": document.allowed_roles,
                "metadata": document.document_metadata,
                "created_at": document.created_at.isoformat(),
                "updated_at": document.updated_at.isoformat(),
            },
            "chunks": [
                {
                    "id": str(chunk.id),
                    "document_id": str(chunk.document_id),
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "allowed_roles": chunk.allowed_roles,
                    "page_start": chunk.page_start,
                    "page_end": chunk.page_end,
                }
                for chunk in chunks
            ],
            "next_cursor": next_cursor,
        }

    return _run_tool(ctx, tool="get_document", operation=operation)


@mcp.tool()
def list_collections(
    ctx: Context,
    cursor: str | None = None,
    limit: Annotated[int, Field(ge=1, le=100)] = 20,
) -> dict[str, Any]:
    """List collections in the API key tenant."""

    def operation(db: Session, principal, request_id: str) -> dict[str, Any]:
        collections, next_cursor = list_collections_service(
            db, principal=principal, limit=limit, cursor=cursor
        )
        return {
            "items": [
                {
                    "id": str(collection.id),
                    "name": collection.name,
                    "chunk_size": collection.chunk_size,
                    "chunk_overlap": collection.chunk_overlap,
                    "created_at": collection.created_at.isoformat(),
                    "updated_at": collection.updated_at.isoformat(),
                }
                for collection in collections
            ],
            "next_cursor": next_cursor,
        }

    return _run_tool(ctx, tool="list_collections", operation=operation)


@mcp.tool()
def ingest_text(
    ctx: Context,
    text: Annotated[str, Field(min_length=1, max_length=26_214_400)],
    collection_id: UUID,
    title: Annotated[str | None, Field(max_length=120)] = None,
    metadata: dict[str, Any] | None = None,
    acl_roles: list[str] | None = None,
    idempotency_key: Annotated[str | None, Field(max_length=128)] = None,
) -> dict[str, Any]:
    """Queue text for asynchronous document ingestion."""

    def operation(db: Session, principal, request_id: str) -> dict[str, Any]:
        if (
            metadata is not None
            and len(json_bytes(metadata)) > settings.metadata_max_bytes
        ):
            raise AppError("validation_error", "Document metadata is too large.", 422)
        if acl_roles is not None and (
            len(acl_roles) > 64 or any(len(label) > 64 for label in acl_roles)
        ):
            raise AppError("validation_error", "ACL labels are invalid.", 422)
        return ingest_text_service(
            db,
            principal=principal,
            text=text,
            collection_id=collection_id,
            title=title,
            metadata=metadata,
            acl_roles=acl_roles,
            idempotency_key=idempotency_key,
            commit=False,
        )

    return _run_tool(ctx, tool="ingest_text", operation=operation)


def json_bytes(value: dict[str, Any]) -> bytes:
    import json

    return json.dumps(value, ensure_ascii=True).encode("utf-8")


def _configure_strict_tool_inputs(server: MCPServer) -> None:
    for tool in server._tool_manager._tools.values():
        tool.fn_metadata.arg_model.model_config["extra"] = "forbid"
        tool.fn_metadata.arg_model.model_rebuild(force=True)
        tool.parameters["additionalProperties"] = False


class McpAuthMiddleware:
    def __init__(self, app):
        self.app = app
        self._embedding_runtime = None
        self._reranker_runtime = None

    def configure_runtime(
        self, *, embedding_runtime: Any, reranker_runtime: Any
    ) -> None:
        self._embedding_runtime = embedding_runtime
        self._reranker_runtime = reranker_runtime

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        cookies = headers.get(b"cookie", b"").decode("latin-1")
        request_id = scope.get("state", {}).get("request_id", "req_unknown")
        if not authorization or "talipot_session=" in cookies:
            response = JSONResponse(
                _error_payload(
                    "unauthenticated", "Authentication is required.", request_id
                ),
                status_code=401,
                headers={"Cache-Control": "no-store", REQUEST_ID_HEADER: request_id},
            )
            await response(scope, receive, send)
            return
        db = SessionLocal()
        try:
            authenticated = get_authenticated_api_key(
                db, authorization, request_id=request_id
            )
            db.commit()
            scope.setdefault("state", {})
            scope["state"].update(
                {
                    "mcp_principal": authenticated.principal,
                    "mcp_db": db,
                    "embedding_runtime": self._embedding_runtime,
                    "reranker_runtime": self._reranker_runtime,
                }
            )
            await self.app(scope, receive, send)
        except AppError as error:
            db.rollback()
            response = JSONResponse(
                _error_payload(error.code, error.message, request_id),
                status_code=error.status_code,
                headers={"Cache-Control": "no-store", REQUEST_ID_HEADER: request_id},
            )
            await response(scope, receive, send)
        except Exception:
            db.rollback()
            response = JSONResponse(
                _error_payload(
                    "service_unavailable",
                    "The MCP service is temporarily unavailable.",
                    request_id,
                ),
                status_code=503,
                headers={"Cache-Control": "no-store", REQUEST_ID_HEADER: request_id},
            )
            await response(scope, receive, send)
        finally:
            db.close()


_allowed_hosts = ["localhost:*", "127.0.0.1:*"]
api_host = settings.api_base_url.split("://", 1)[-1].rstrip("/")
if api_host not in _allowed_hosts:
    _allowed_hosts.append(api_host)
_transport_security = TransportSecuritySettings(
    allowed_hosts=_allowed_hosts,
    allowed_origins=settings.cors_origin_list,
)
_configure_strict_tool_inputs(mcp)
mcp_http_app = McpAuthMiddleware(
    mcp.streamable_http_app(
        streamable_http_path="/mcp",
        transport_security=_transport_security,
    )
)


def create_mcp_runtime() -> tuple[MCPServer, McpAuthMiddleware]:
    server = RagMcpServer(
        "Talipot RAG MCP",
        instructions=(
            "Tenant-scoped retrieval and ingestion backed by Talipot RAG REST services."
        ),
    )
    for tool in (search_knowledge, get_document, list_collections, ingest_text):
        server.add_tool(tool)
    _configure_strict_tool_inputs(server)
    http_app = McpAuthMiddleware(
        server.streamable_http_app(
            streamable_http_path="/mcp",
            transport_security=_transport_security,
        )
    )
    return server, http_app
