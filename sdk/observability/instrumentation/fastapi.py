"""FastAPI request correlation, metrics, tracing and the metrics endpoint."""

from hmac import compare_digest
from ipaddress import ip_address
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry.trace import SpanKind
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.routing import Match

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.context import (
    bind_context,
    request_context,
    reset_context,
)
from sdk.observability.errors import record_error
from sdk.observability.logger import get_logger
from sdk.observability.metrics import get_metrics, metrics_content_type
from sdk.observability.timers import Stopwatch
from sdk.observability.tracing import span

_METRICS_HEADER = "x-metrics-token"


def _route_template(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    for candidate in request.app.router.routes:
        match, _ = candidate.matches(request.scope)
        if match == Match.FULL:
            value = getattr(candidate, "path", None)
            if isinstance(value, str) and value:
                return value
    return "unmatched"


def _metrics_token(request: Request) -> str:
    supplied = request.headers.get(_METRICS_HEADER, "")
    if supplied:
        return supplied
    authorization = request.headers.get("authorization", "")
    scheme, _, value = authorization.partition(" ")
    return value if scheme.lower() == "bearer" else ""


class RequestObservabilityMiddleware(BaseHTTPMiddleware):
    """One bounded request context, span, log entry and metric observation."""

    def __init__(self, app: Any, config: ObservabilityConfig) -> None:
        super().__init__(app)
        self.config = config
        self.log = get_logger("api")
        self.ignore_paths = {
            config.metrics_path,
            "/docs",
            "/openapi.json",
            "/redoc",
        }

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.url.path in self.ignore_paths:
            return await call_next(request)
        context, request_ok, correlation_ok = request_context(
            request.headers.get("x-request-id"),
            request.headers.get("x-correlation-id"),
        )
        token = bind_context(
            request_id=context.request_id,
            correlation_id=context.correlation_id,
        )
        request.state.request_id = context.request_id
        request.state.correlation_id = context.correlation_id
        route = _route_template(request)
        method = request.method.upper()
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
            method = "OTHER"
        initial_route = route
        status_code = 500
        error_category: str | None = None
        stopwatch = Stopwatch()
        metrics = get_metrics()
        metrics.http_in_progress(method, route, 1)
        try:
            with span(
                f"{method} {route}",
                kind=SpanKind.SERVER,
                component="api",
                attributes={
                    "http.method": method,
                    "http.route": route,
                },
            ) as http_span:
                try:
                    response = await call_next(request)
                except Exception as error:
                    observation = record_error(
                        error,
                        component="api",
                        correlation_id=context.correlation_id,
                    )
                    error_category = observation.category.value
                    raise
                route = _route_template(request)
                status_code = response.status_code
                http_span.update_name(f"{method} {route}")
                http_span.set_attribute("http.route", route)
                http_span.set_attribute("http.status_code", status_code)
                response.headers["x-request-id"] = context.request_id or ""
                response.headers["x-correlation-id"] = context.correlation_id or ""
                response.headers["x-request-id-accepted"] = (
                    "true" if request_ok else "false"
                )
                return response
        finally:
            duration = stopwatch.elapsed_seconds
            metrics.http_in_progress(method, initial_route, -1)
            metrics.http_request(method, route, status_code, duration)
            fields: dict[str, object] = {
                "http_method": method,
                "http_route": route,
                "status_code": status_code,
                "duration_ms": stopwatch.elapsed_ms,
                "status": "success" if status_code < 500 else "failure",
                "request_id_accepted": request_ok,
                "correlation_id_accepted": correlation_ok,
            }
            if error_category is not None:
                fields["error_category"] = error_category
            if status_code >= 500:
                self.log.error("http.request.failed", **fields)
            else:
                self.log.info("http.request.completed", **fields)
            reset_context(token)


def _metrics_response(config: ObservabilityConfig, request: Request) -> Response:
    if not config.effective_metrics_enabled:
        return JSONResponse(
            {"error": {"status": 404, "message": "Metrics are disabled"}},
            status_code=404,
        )
    if config.metrics_token:
        supplied = _metrics_token(request)
        if not supplied or not compare_digest(
            supplied.encode(), config.metrics_token.encode()
        ):
            return Response(status_code=401)
    else:
        try:
            address = ip_address(request.client.host if request.client else "")
            allowed = address.is_loopback or (
                config.monitoring_enabled and address.is_private
            )
        except ValueError:
            allowed = False
        if not allowed or config.environment in {"staging", "production"}:
            return Response(status_code=401)
    return Response(
        content=get_metrics().render(),
        media_type=metrics_content_type(),
        headers={"Cache-Control": "no-store"},
    )


def install_metrics_route(app: FastAPI, config: ObservabilityConfig) -> None:
    path = config.metrics_path
    if any(getattr(route, "path", None) == path for route in app.routes):
        raise ValueError("Metrics path collides with an application route.")

    async def metrics_endpoint(request: Request) -> Response:
        return _metrics_response(config, request)

    app.add_api_route(
        path,
        metrics_endpoint,
        methods=["GET"],
        include_in_schema=False,
        name="metrics",
        tags=["system"],
    )


def install_fastapi_observability(app: FastAPI, config: ObservabilityConfig) -> None:
    if getattr(app.state, "observability_installed", False):
        return
    install_metrics_route(app, config)
    app.add_middleware(RequestObservabilityMiddleware, config=config)
    app.state.observability_installed = True


__all__: list[str] = [
    "RequestObservabilityMiddleware",
    "install_fastapi_observability",
    "install_metrics_route",
]
