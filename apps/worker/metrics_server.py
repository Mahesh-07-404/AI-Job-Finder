"""Dedicated worker metrics endpoint."""

from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from threading import Lock, Thread
from typing import Any

from prometheus_client import CONTENT_TYPE_LATEST

from sdk.observability.configuration import ObservabilityConfig
from sdk.observability.logger import get_logger
from sdk.observability.metrics import get_metrics


class _Handler(BaseHTTPRequestHandler):
    config: ObservabilityConfig

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler contract
        if self.path.split("?", 1)[0] != self.config.metrics_path:
            self.send_error(404)
            return
        if not self.config.effective_metrics_enabled:
            self.send_error(404)
            return
        if self.config.metrics_token:
            supplied = self.headers.get("x-metrics-token", "")
            if not supplied:
                scheme, _, value = self.headers.get("authorization", "").partition(" ")
                supplied = value if scheme.lower() == "bearer" else ""
            if not supplied or not compare_digest(
                supplied.encode(), self.config.metrics_token.encode()
            ):
                self.send_error(401)
                return
        else:
            address = ip_address(self.client_address[0])
            local = address.is_loopback or (
                self.config.monitoring_enabled and address.is_private
            )
            if not local or self.config.environment in {"staging", "production"}:
                self.send_error(401)
                return
        payload = get_metrics().render()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPE_LATEST)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return None


class WorkerMetricsServer:
    """A bounded HTTP server owned by the asyncio worker."""

    def __init__(
        self,
        config: ObservabilityConfig,
        *,
        host: str | None = None,
        port: int | None = None,
    ) -> None:
        self.config = config
        self.host = host if host is not None else config.metrics_worker_host
        self.port = port if port is not None else config.metrics_worker_port
        self._server: ThreadingHTTPServer | None = None
        self._thread: Thread | None = None
        self._lock = Lock()

    def start(self) -> None:
        with self._lock:
            if self._server is not None:
                return
            if not self.config.effective_metrics_enabled:
                return
            handler: Any = type(
                "HiringMetricsHandler",
                (_Handler,),
                {"config": self.config},
            )
            server = ThreadingHTTPServer((self.host, self.port), handler)
            server.daemon_threads = True
            thread = Thread(
                target=server.serve_forever,
                name="hiring-worker-metrics",
                daemon=True,
            )
            thread.start()
            self._server, self._thread = server, thread
            get_logger("worker").info(
                "worker.metrics.started",
                status="started",
                http_route=self.config.metrics_path,
            )

    def stop(self) -> None:
        with self._lock:
            server, thread = self._server, self._thread
            self._server, self._thread = None, None
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=5)


__all__ = ["WorkerMetricsServer"]
