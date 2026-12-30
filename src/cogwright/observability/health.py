"""A small HTTP surface for the container and the dashboard.

Two endpoints and nothing else: `/health` (with `/healthz` and `/readyz` as the
aliases orchestrators look for) answers whether this database is usable right now, and
`/metrics` returns the Prometheus registry. Both read the same facts `cogwright doctor`
prints, so a green probe and a healthy doctor cannot disagree.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from cogwright.cli.doctor import inspect
from cogwright.cli.runtime import Runtime
from cogwright.observability.metrics import render_from, render_metrics

HEALTH_PATHS = ("/health", "/healthz", "/readyz")
METRICS_PATHS = ("/metrics",)


def health_payload(runtime: Runtime) -> dict[str, Any]:
    """The facts a probe needs, from the same inspection the doctor command uses."""
    report = inspect(runtime)
    return {
        "ok": bool(report["ok"]),
        "schema_version": report["schema_version"],
        "pending_migrations": report["pending_migrations"],
        "audit_ok": report["audit"]["ok"],
        "counts": report["counts"],
    }


class _Handler(BaseHTTPRequestHandler):
    """Answers the two endpoints; every other path is a 404."""

    server_version = "cogwright-health"
    #: Replaced per server instance; the class attribute is only a placeholder so the
    #: handler can be built without a factory in a test.
    runtime_factory: Callable[[], Runtime] | None = None

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in HEALTH_PATHS:
            factory = self.runtime_factory
            if factory is None:  # pragma: no cover - every server sets one
                self._send(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    "application/json",
                    json.dumps({"ok": False, "error": "no runtime"}).encode(),
                )
                return
            try:
                with factory() as runtime:
                    payload = health_payload(runtime)
            except Exception as failure:  # a probe must answer, not raise
                self._send(
                    HTTPStatus.SERVICE_UNAVAILABLE,
                    "application/json",
                    json.dumps({"ok": False, "error": str(failure)}).encode(),
                )
                return
            status = HTTPStatus.OK if payload["ok"] else HTTPStatus.SERVICE_UNAVAILABLE
            self._send(status, "application/json", json.dumps(payload).encode())
            return
        if path in METRICS_PATHS:
            factory = getattr(self, "runtime_factory", None)
            try:
                if factory is None:  # pragma: no cover - the handler always carries one
                    raise RuntimeError("no runtime factory")
                with factory() as runtime:
                    body = render_from(runtime.database)
            except Exception:  # a probe must answer, not raise
                body = render_metrics()
            self._send(HTTPStatus.OK, "text/plain; version=0.0.4", body)
            return
        self._send(
            HTTPStatus.NOT_FOUND, "application/json", json.dumps({"error": "not found"}).encode()
        )

    def _send(self, status: HTTPStatus, content_type: str, body: bytes) -> None:
        self.send_response(int(status))
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - base signature
        """Silence the default stderr log: the CLI owns logging, not the server."""


class _Server(ThreadingHTTPServer):
    """Threaded, with daemon request threads so a stop never waits on a client."""

    daemon_threads = True
    allow_reuse_address = True


class HealthServer:
    """A threaded HTTP server on a port, startable and stoppable from a test."""

    def __init__(
        self, runtime_factory: Callable[[], Runtime], host: str = "127.0.0.1", port: int = 8080
    ) -> None:
        handler = type(
            "_BoundHandler", (_Handler,), {"runtime_factory": staticmethod(runtime_factory)}
        )
        self._httpd = _Server((host, port), handler)
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        host, port = self._httpd.server_address[:2]
        return str(host), int(port)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def serve_forever(self) -> None:
        self._httpd.serve_forever()

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)


__all__ = ["HEALTH_PATHS", "METRICS_PATHS", "HealthServer", "health_payload"]
