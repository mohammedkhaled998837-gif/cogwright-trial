"""`cogwright serve`: the health and metrics surface a container reads."""

from __future__ import annotations

import signal
import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_lines
from cogwright.cli.runtime import Runtime
from cogwright.observability.health import HealthServer


class _StoppedError(Exception):
    """Raised by the signal handler so the serve loop unwinds like any other stop."""

    def __init__(self, signum: int) -> None:
        super().__init__(f"signal {signum}")
        self.signum = signum


@click.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True, help="Address to bind.")
@click.option("--port", default=8080, show_default=True, help="Port to bind.")
@click.pass_context
def serve_command(ctx: click.Context, host: str, port: int) -> None:
    """Serve /health and /metrics until interrupted."""
    server = build_server(ctx, host=host, port=port)
    bound_host, bound_port = server.address
    emit_lines([f"serving health and metrics on http://{bound_host}:{bound_port}"], sys.stdout)

    # A container stops a service with SIGTERM. Left unhandled that is exit 143 with the
    # listening socket closed by the kernel, and a log that says nothing about why; the
    # handler below stops the server the way a person would, and says so.
    def _stop(signum: int, _frame: object) -> None:
        raise _StoppedError(signum)

    previous = {signal.SIGTERM: signal.signal(signal.SIGTERM, _stop)}
    try:
        server.serve_forever()  # pragma: no cover - blocks until interrupted
    except (KeyboardInterrupt, _StoppedError):  # pragma: no cover - a stop, not a failure
        server.stop()
        emit_lines(["stopped"], sys.stdout)
    finally:  # pragma: no cover - restoring the process's own handlers
        for which, handler in previous.items():
            signal.signal(which, handler)


def build_server(ctx: click.Context, *, host: str, port: int) -> HealthServer:
    """A server whose every request opens its own runtime from these settings."""
    with runtime_from(ctx) as runtime:
        settings = runtime.settings
    return HealthServer(lambda: Runtime(settings), host=host, port=port)
