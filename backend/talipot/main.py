import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from talipot.api.v1.health import router as health_router
from talipot.api.v1.router import content_router
from talipot.api.v1.router import router as api_router
from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.core.logging import redact_path
from talipot.core.ml_models import (
    EmbeddingRuntimeError,
    load_embedding_runtime,
    load_reranker_runtime,
)
from talipot.core.rate_limit import DatabaseRateLimiter
from talipot.core.request_id import REQUEST_ID_HEADER, resolve_request_id
from talipot.db.session import SessionLocal
from talipot.mcp.server import create_mcp_runtime, mcp, mcp_http_app
from talipot.services.audit import record_event


@asynccontextmanager
async def lifespan(application: FastAPI):
    try:
        application.state.embedding_runtime = load_embedding_runtime()
    except EmbeddingRuntimeError:
        settings = get_settings()
        if (
            Path(settings.embedding_model_path).exists()
            or Path(settings.embedding_manifest_path).exists()
        ):
            raise
        application.state.embedding_runtime = None
    application.state.reranker_runtime = load_reranker_runtime()
    runtime_mcp = mcp
    runtime_http_app = mcp_http_app
    if getattr(application.state, "mcp_runtime_started", False):
        runtime_mcp, runtime_http_app = create_mcp_runtime()
        for route in application.routes:
            if getattr(route, "path", None) in {"", "/mcp"}:
                route.app = runtime_http_app
                break
    runtime_http_app.configure_runtime(
        embedding_runtime=application.state.embedding_runtime,
        reranker_runtime=application.state.reranker_runtime,
    )
    application.state.mcp_runtime_started = True
    async with runtime_mcp.session_manager.run():
        yield


settings = get_settings()
settings.validate_production()
logger = logging.getLogger("talipot.access")
logging.getLogger("uvicorn.access").disabled = True
_upload_client_rate_limiter = DatabaseRateLimiter(
    SessionLocal,
    attempts=settings.upload_rate_limit_attempts,
    window_seconds=settings.upload_rate_limit_window_seconds,
)
app = FastAPI(title="Talipot RAG API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-CSRF-Token",
        "X-Request-ID",
        "Idempotency-Key",
        "Mcp-Method",
        "Mcp-Protocol-Version",
        "Mcp-Session-Id",
    ],
)
app.include_router(health_router)
app.include_router(api_router, prefix="/v1")
app.include_router(content_router, prefix="/v1")
app.mount("", mcp_http_app)


def log_audit_failure(request_id: str) -> None:
    logger.warning("authorization denial audit write failed request_id=%s", request_id)


def _password_reset_issuance_path(request: Request) -> str | None:
    if request.method != "POST":
        return None
    parts = request.url.path.strip("/").split("/")
    if (
        len(parts) == 4
        and parts[:2] == ["v1", "members"]
        and parts[3] == "password-reset"
    ):
        return "members"
    if len(parts) == 3 and parts[:2] == ["v1", "invitations"]:
        return "pending_invitation"
    return None


def _record_password_reset_denial(
    request: Request, *, code: str, issuance_path: str
) -> None:
    if getattr(request.state, "password_reset_denial_audited", False):
        return
    request.state.password_reset_denial_audited = True
    authenticated = getattr(request.state, "authenticated", None)
    db = getattr(request.state, "db", None)
    if authenticated is None or db is None:
        return
    try:
        db.rollback()
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type=authenticated.actor_type,
            actor_id=authenticated.actor_id,
            action="password.reset_denied",
            result="denied",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"issuance_path": issuance_path, "code": code},
        )
        db.commit()
    except Exception:
        db.rollback()
        log_audit_failure(getattr(request.state, "request_id", "req_unknown"))


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = request_id
    started_at = time.monotonic()
    response = None
    if request.method == "POST" and request.url.path == "/v1/documents":
        # ASGI server peer addresses are used here; forwarded headers are not trusted.
        client_host = request.client.host if request.client else "unknown"
        retry_after = _upload_client_rate_limiter.consume([f"upload-ip:{client_host}"])
        if retry_after is not None:
            response = JSONResponse(
                status_code=429,
                content=_error_payload(
                    request,
                    "rate_limited",
                    "Too many upload attempts. Try again later.",
                    [{"field": "retry_after", "message": str(retry_after)}],
                ),
                headers={"Retry-After": str(retry_after)},
            )
    if response is None:
        response = await call_next(request)
    _record_search_telemetry(request, response, started_at)
    response.headers[REQUEST_ID_HEADER] = request_id
    if request.url.path.startswith(
        (
            "/v1/auth/",
            "/v1/password-reset",
            "/v1/members",
            "/v1/audit-events",
            "/v1/invitations",
            "/v1/collections",
            "/v1/documents",
            "/v1/search",
            "/v1/api-keys",
            "/v1/mcp",
            "/v1/observability",
            "/v1/workspace/settings",
            "/mcp",
        )
    ):
        response.headers["Cache-Control"] = "no-store"
    if request.url.path.startswith(
        ("/v1/invitations", "/v1/password-reset", "/v1/members")
    ):
        response.headers["Referrer-Policy"] = "no-referrer"
    logger.info(
        "%s %s %s request_id=%s",
        request.method,
        redact_path(request.url.path),
        response.status_code,
        request_id,
    )
    return response


def _error_payload(request: Request, code: str, message: str, details=None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or [],
            "request_id": getattr(request.state, "request_id", "req_unknown"),
        }
    }


def _record_search_telemetry(request: Request, response, started_at: float) -> None:
    if request.method != "POST" or request.url.path != "/v1/search":
        return
    authenticated = getattr(request.state, "authenticated", None)
    db = getattr(request.state, "db", None)
    if authenticated is None or db is None:
        return
    status_code = response.status_code
    action = "search.completed" if status_code < 400 else "search.failed"
    result = (
        "ok"
        if status_code < 400
        else "denied"
        if status_code in {401, 403}
        else "failed"
    )
    metadata = {
        "http_status": status_code,
        "latency_ms": min(600_000, max(0, int((time.monotonic() - started_at) * 1000))),
    }
    for key in ("result_count", "rerank_applied"):
        if hasattr(request.state, key):
            metadata[key] = getattr(request.state, key)
    if status_code >= 400:
        metadata["error_code"] = {
            401: "unauthenticated",
            403: "forbidden",
            404: "not_found",
            422: "validation_error",
            429: "rate_limited",
            503: "service_unavailable",
        }.get(status_code, "request_failed")
    try:
        db.rollback()
        record_event(
            db,
            tenant_id=authenticated.principal.tenant_id,
            actor_type=authenticated.actor_type,
            actor_id=authenticated.actor_id,
            action=action,
            result=result,
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="search",
            resource_id="/v1/search",
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata=metadata,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.warning(
            "search telemetry write failed request_id=%s",
            getattr(request.state, "request_id", "req_unknown"),
        )


def _is_content_denial(request: Request, status_code: int) -> bool:
    return status_code in {403, 404, 413, 415, 422} and request.url.path.startswith(
        ("/v1/collections", "/v1/documents")
    )


def _record_content_denial(request: Request, code: str) -> None:
    authenticated = getattr(request.state, "authenticated", None)
    db = getattr(request.state, "db", None)
    owned_session = False
    if authenticated is None:
        db = db or SessionLocal()
        owned_session = True
        try:
            from talipot.services.auth import get_authenticated_session

            authenticated = get_authenticated_session(
                db,
                request.cookies.get(get_settings().session_cookie_name),
            )
        except AppError:
            authenticated = None
    if authenticated is None or db is None:
        if owned_session:
            db.close()
        return
    try:
        db.rollback()
        route = request.scope.get("route")
        route_name = getattr(route, "path", request.url.path)
        record_event(
            db,
            tenant_id=authenticated.tenant.id,
            actor_type=authenticated.actor_type,
            actor_id=authenticated.actor_id,
            action="authorization.denied",
            result="denied",
            request_id=getattr(request.state, "request_id", "req_unknown"),
            resource_type="http_route",
            resource_id=route_name,
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            metadata={"code": code},
        )
        db.commit()
    except Exception:
        db.rollback()
        log_audit_failure(getattr(request.state, "request_id", "req_unknown"))
    finally:
        if owned_session:
            db.close()


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    issuance_path = _password_reset_issuance_path(request)
    if issuance_path is not None:
        _record_password_reset_denial(
            request, code=exc.code, issuance_path=issuance_path
        )
    if _is_content_denial(request, exc.status_code):
        _record_content_denial(request, exc.code)
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_payload(request, exc.code, exc.message, exc.details),
        headers={"Retry-After": exc.details[0]["message"]}
        if exc.code == "rate_limited" and exc.details
        else None,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    issuance_path = _password_reset_issuance_path(request)
    if issuance_path is not None:
        _record_password_reset_denial(
            request, code="validation_error", issuance_path=issuance_path
        )
    if _is_content_denial(request, 422):
        _record_content_denial(request, "validation_error")
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"] if part != "body"),
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=_error_payload(
            request, "validation_error", "Request validation failed.", details
        ),
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, _exc: Exception) -> JSONResponse:
    logger.error(
        "unexpected request failure request_id=%s",
        getattr(request.state, "request_id", "req_unknown"),
    )
    return JSONResponse(
        status_code=500,
        content=_error_payload(
            request,
            "internal_error",
            "An unexpected server error occurred.",
        ),
    )
