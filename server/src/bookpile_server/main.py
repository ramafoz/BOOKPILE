import hmac
import json
import logging
from hashlib import sha256
from time import perf_counter
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import iter_route_contexts

from .api.admin_page import router as admin_page_router
from .api.routes.catalogue import router as catalogue_router
from .api.routes.auth import router as auth_router
from .api.routes.admin_access import router as admin_access_router
from .api.routes.admin_accounts import router as admin_accounts_router
from .api.routes.admin_account_actions import router as admin_account_actions_router
from .api.routes.admin_invitations import router as admin_invitations_router
from .api.routes.admin_security_cases import router as admin_security_cases_router
from .api.routes.libraries import router as libraries_router
from .api.routes.loans import overview_router as loans_overview_router, router as loans_router
from .api.routes.imports import router as imports_router
from .api.routes.exports import router as exports_router
from .api.routes.physical_library import router as physical_library_router
from .api.routes.readings import overview_router as readings_overview_router, router as readings_router
from .api.routes.profiles import router as profiles_router
from .services.storage_domain import InsufficientSharedCapacity
from .api.dependencies import (
    PrivateObjectStorageDependency,
    SessionDependency,
    apply_mutation_limits,
)
from .config import get_settings
from .error_reporting import (
    capture_unhandled_request_error,
    initialize_error_reporting,
)
from .database import SessionFactory
from .general_api_limits import GeneralApiRateLimitMiddleware
from .operations import readiness_checks
from .proxy_headers import TrustedProxyHeadersMiddleware


request_logger = logging.getLogger("bookpile.requests")
error_logger = logging.getLogger("bookpile.errors")

# Uvicorn deliberately runs without its access logger and does not attach a
# handler to unrelated application logger names. Give the privacy-minimized
# BOOKPILE request events their own stderr path so Docker's journald driver
# receives them in hosted deployments. Keep propagation enabled for test and
# operator-provided handlers; Uvicorn's default root logger has no handler, so
# production writes exactly once.
if not any(
    getattr(handler, "_bookpile_request_handler", False)
    for handler in request_logger.handlers
):
    request_handler = logging.StreamHandler()
    request_handler.setFormatter(logging.Formatter("%(message)s"))
    setattr(request_handler, "_bookpile_request_handler", True)
    request_logger.addHandler(request_handler)
request_logger.setLevel(logging.INFO)


def _request_client_key(client_ip: str | None, secret: str) -> str | None:
    if not client_ip:
        return None
    return hmac.new(
        secret.encode("utf-8"),
        f"request-log\0{client_ip}".encode("utf-8"),
        sha256,
    ).hexdigest()[:16]


def _request_outcome_class(status_code: int) -> str:
    return {
        401: "unauthenticated",
        403: "forbidden",
        404: "not_found",
        422: "invalid",
        429: "rate_limited",
    }.get(
        status_code,
        "server_error"
        if status_code >= 500
        else "client_error"
        if status_code >= 400
        else "success",
    )


def create_app(*, rate_limit_session_factory=SessionFactory) -> FastAPI:
    settings = get_settings()
    initialize_error_reporting(settings)
    app = FastAPI(
        title="BOOKPILE Server",
        version="0.1.0-dev",
        description="Multi-user foundation with first-party authentication.",
        docs_url="/docs" if settings.api_docs_enabled else None,
        redoc_url="/redoc" if settings.api_docs_enabled else None,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_values)
    mutation_dependency = [Depends(apply_mutation_limits)]
    app.include_router(
        auth_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(admin_access_router, prefix="/api/v1")
    app.include_router(admin_accounts_router, prefix="/api/v1")
    app.include_router(admin_account_actions_router, prefix="/api/v1")
    app.include_router(admin_invitations_router, prefix="/api/v1")
    app.include_router(admin_security_cases_router, prefix="/api/v1")
    app.include_router(admin_page_router)
    app.include_router(
        catalogue_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(
        libraries_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(
        physical_library_router,
        prefix="/api/v1",
        dependencies=mutation_dependency,
    )
    app.include_router(
        readings_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(
        readings_overview_router,
        prefix="/api/v1",
        dependencies=mutation_dependency,
    )
    app.include_router(
        loans_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(
        loans_overview_router,
        prefix="/api/v1",
        dependencies=mutation_dependency,
    )
    app.include_router(
        imports_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(
        exports_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.include_router(
        profiles_router, prefix="/api/v1", dependencies=mutation_dependency
    )
    app.add_middleware(
        GeneralApiRateLimitMiddleware,
        settings=settings,
        session_factory=rate_limit_session_factory,
    )

    @app.exception_handler(InsufficientSharedCapacity)
    async def storage_capacity_error(
        _request: Request, _exc: InsufficientSharedCapacity
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": "Shared storage capacity is insufficient."},
        )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        request_id = uuid4().hex
        started = perf_counter()
        status_code = 500
        response = None
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception as exc:
            if not settings.is_hosted:
                raise
            capture_unhandled_request_error(exc, request_id, settings)
            error_logger.error(
                json.dumps(
                    {
                        "event": "unhandled_request_error",
                        "request_id": request_id,
                        "error_type": type(exc).__name__,
                        "deployment_revision": settings.deployment_revision,
                    },
                    separators=(",", ":"),
                )
            )
            response = JSONResponse(
                status_code=500,
                content={
                    "detail": "BOOKPILE could not complete that request.",
                    "request_id": request_id,
                },
            )
        finally:
            route = request.scope.get("route")
            route_path = route_templates.get(id(route), "unmatched")
            content_length = (
                response.headers.get("content-length") if response else None
            )
            response_bytes = (
                int(content_length)
                if content_length and content_length.isdecimal()
                else None
            )
            request_event: dict[str, object] = {
                "event": "http_request",
                "schema_version": 2,
                "request_id": request_id,
                "method": request.method,
                "route": route_path,
                "status": status_code,
                "outcome_class": _request_outcome_class(status_code),
                "response_bytes": response_bytes,
                "client_key": _request_client_key(
                    request.client.host if request.client else None,
                    settings.rate_limit_key_secret,
                ),
                "duration_ms": round((perf_counter() - started) * 1000, 2),
                "deployment_revision": settings.deployment_revision,
            }
            readiness_failed_check = getattr(
                request.state, "readiness_failed_check", None
            )
            if readiness_failed_check is not None:
                request_event["failed_check"] = readiness_failed_check
            request_logger.info(json.dumps(request_event, separators=(",", ":")))
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        if settings.is_hosted:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if (
            status_code >= 400
            or request.url.path.startswith("/api/v1/auth")
            or request.url.path.endswith("/cover")
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    # Starlette wraps the most recently added middleware around earlier ones.
    # Resolve the trusted proxy scope before the HTTP logger creates Request.
    app.add_middleware(
        TrustedProxyHeadersMiddleware,
        trusted_networks=settings.trusted_proxy_networks,
    )

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "edition": "server",
            "revision": settings.deployment_revision,
        }

    @app.get("/health/live", include_in_schema=False)
    def liveness() -> dict[str, str]:
        return {"status": "alive", "revision": settings.deployment_revision}

    @app.get("/health/ready", include_in_schema=False)
    def readiness(
        request: Request,
        session: SessionDependency,
        object_storage: PrivateObjectStorageDependency,
    ):
        checks = readiness_checks(session, object_storage)
        failed_checks = [name for name, status in checks.items() if status != "ready"]
        if failed_checks:
            request.state.readiness_failed_check = "_".join(failed_checks)
        return JSONResponse(
            status_code=503 if failed_checks else 200,
            content={
                "status": "unavailable" if failed_checks else "ready",
                "revision": settings.deployment_revision,
                "checks": checks,
            },
        )

    # Included routes in the request scope lack their router prefixes.
    # Only log registered templates, never a request path or its parameters.
    route_templates = {
        id(context.original_route): context.path
        for context in iter_route_contexts(app.routes)
        if context.path
    }
    return app


app = create_app()

