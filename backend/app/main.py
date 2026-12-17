import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.health import router as health_router
from app.api.v1.router import router as api_router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import redact_path
from app.core.request_id import REQUEST_ID_HEADER, resolve_request_id
from app.db.session import SessionLocal
from app.services.audit import record_event


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield


settings = get_settings()
settings.validate_production()
logger = logging.getLogger("rag_brain.access")
logging.getLogger("uvicorn.access").disabled = True
app = FastAPI(title="RAG Brain API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
)
app.include_router(health_router)
app.include_router(api_router, prefix="/v1")


def log_audit_failure(request_id: str) -> None:
    logger.warning("authorization denial audit write failed request_id=%s", request_id)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    if request.url.path.startswith(
        ("/v1/auth/", "/v1/audit-events", "/v1/invitations")
    ):
        response.headers["Cache-Control"] = "no-store"
    if request.url.path.startswith("/v1/invitations"):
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


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    if exc.status_code == 403:
        authenticated = getattr(request.state, "authenticated", None)
        db = getattr(request.state, "db", None)
        owned_session = False
        if authenticated is None:
            db = db or SessionLocal()
            owned_session = True
            try:
                from app.services.auth import get_authenticated_session

                authenticated = get_authenticated_session(
                    db,
                    request.cookies.get(get_settings().session_cookie_name),
                )
            except AppError:
                authenticated = None
        if authenticated is not None and db is not None:
            try:
                db.rollback()
                route = request.scope.get("route")
                route_name = getattr(route, "path", request.url.path)
                record_event(
                    db,
                    tenant_id=authenticated.tenant.id,
                    actor_type="user",
                    actor_id=str(authenticated.user.id),
                    action="authorization.denied",
                    result="denied",
                    request_id=getattr(request.state, "request_id", "req_unknown"),
                    resource_type="http_route",
                    resource_id=route_name,
                    ip=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"),
                    metadata={"code": exc.code},
                )
                db.commit()
            except Exception:
                db.rollback()
                log_audit_failure(getattr(request.state, "request_id", "req_unknown"))
            finally:
                if owned_session:
                    db.close()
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
