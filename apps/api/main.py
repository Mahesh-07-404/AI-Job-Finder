"""Minimal HTTP application and server entry point."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Literal

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse, Response

from apps.agent_research_api import router as agent_research_router
from apps.application_api import router as application_router
from apps.auth import UserService
from apps.career_api import router as career_router
from apps.config import SERVICE, VERSION, Settings, load_settings
from apps.contact_intelligence_api import router as contacts_router
from apps.draft_api import router as draft_router
from apps.hiring_api import router as hiring_router
from apps.job_api import router as job_router
from apps.observability import setup as setup_observability
from apps.observability import stop as stop_observability
from apps.observability_health import health_payload, readiness_report
from apps.recruitment_api import router as recruitment_router
from apps.research_api import router as research_router
from apps.settings_api import router as settings_router
from apps.workflow_api import router as workflow_router
from database.connection import Database
from sdk.observability.instrumentation.fastapi import install_fastapi_observability


class VersionResponse(BaseModel):
    service: str
    version: str


class HealthResponse(VersionResponse):
    status: Literal["ok"] = "ok"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    database = Database(app.state.settings)
    app.state.database = database
    app.state.started = True
    try:
        yield
    finally:
        app.state.started = False
        await database.close()
        stop_observability()


def _correlation_headers(request: Request) -> dict[str, str]:
    request_id = getattr(request.state, "request_id", None)
    correlation_id = getattr(request.state, "correlation_id", None)
    headers: dict[str, str] = {}
    if isinstance(request_id, str) and request_id:
        headers["x-request-id"] = request_id
    if isinstance(correlation_id, str) and correlation_id:
        headers["x-correlation-id"] = correlation_id
    return headers


async def http_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    return JSONResponse(
        {"error": {"status": exc.status_code, "message": "Request rejected"}},
        status_code=exc.status_code,
        headers={**(exc.headers or {}), **_correlation_headers(request)},
    )


async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        {"error": {"status": 500, "message": "Internal server error"}},
        status_code=500,
        headers=_correlation_headers(request),
    )


async def invalid_request(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        {"error": {"status": 422, "message": "Invalid request"}},
        status_code=422,
        headers=_correlation_headers(request),
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else load_settings()
    observability = setup_observability(config, "api")
    app = FastAPI(
        title=config.app_name, version=VERSION, debug=False, lifespan=lifespan
    )
    app.state.settings = config
    app.state.observability = observability
    app.include_router(workflow_router)
    app.include_router(job_router)
    app.include_router(research_router)
    app.include_router(hiring_router)
    app.include_router(recruitment_router)
    app.include_router(contacts_router)
    app.include_router(career_router)
    app.include_router(application_router)
    app.include_router(draft_router)
    app.include_router(settings_router)
    if config.security.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(config.security.allowed_origins),
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Idempotency-Key",
                "X-Document-Filename",
            ],
        )

    @app.get("/v1/me", tags=["account"])
    async def me(service: UserService) -> dict[str, str]:
        return {"user_id": str(service.owner_id)}

    app.include_router(agent_research_router)

    @app.middleware("http")
    async def private_cache(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if request.url.path.startswith("/v1/"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(Exception, unexpected_error)
    install_fastapi_observability(app, observability)

    @app.get("/health", tags=["system"])
    async def health() -> HealthResponse:
        return HealthResponse(service=SERVICE, version=VERSION)

    @app.get("/ready", tags=["system"])
    async def ready() -> JSONResponse:
        database: Database = app.state.database
        status = await database.status()
        report = await readiness_report(config, database)
        return JSONResponse(
            health_payload(report, status),
            status_code=200 if report.status != "not_ready" else 503,
        )

    @app.get("/version", tags=["system"])
    async def version_info() -> VersionResponse:
        return VersionResponse(service=SERVICE, version=VERSION)

    return app


def serve() -> None:
    settings = load_settings()
    uvicorn.run(
        create_app(settings),
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.log_level.lower(),
        access_log=False,
        log_config=None,
        loop="database.connection:database_loop",
        proxy_headers=bool(settings.security.trusted_proxies),
        forwarded_allow_ips=",".join(settings.security.trusted_proxies),
    )
