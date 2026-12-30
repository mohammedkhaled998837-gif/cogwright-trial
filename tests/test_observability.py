"""The health surface and the metrics registry a container reads."""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any, cast

import pytest
from sentry_sdk.transport import Transport

from cogwright.cli.main import invoke, main
from cogwright.cli.runtime import Runtime
from cogwright.config import Settings
from cogwright.observability.errors import install_error_reporting, is_crash
from cogwright.observability.health import HealthServer
from cogwright.observability.metrics import command_label, render_from, render_metrics
from cogwright.store.database import Database, DatabaseConfig


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "cogwright.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(database))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    return database


def _get(url: str) -> tuple[int, str]:
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.read().decode()


def test_the_health_endpoint_answers_from_the_doctor_report(cli_env: Path) -> None:
    settings = Settings.from_env()
    server = HealthServer(lambda: Runtime(settings), port=0)
    server.start()
    try:
        host, port = server.address
        status, body = _get(f"http://{host}:{port}/health")
        assert status == 200
        payload = json.loads(body)
        assert payload["ok"] is True
        assert payload["schema_version"] >= 1
        assert payload["audit_ok"] is True
        for alias in ("/healthz", "/readyz"):
            assert _get(f"http://{host}:{port}{alias}")[0] == 200
    finally:
        server.stop()


def test_the_metrics_endpoint_serves_the_registry(cli_env: Path) -> None:
    settings = Settings.from_env()
    invoke(["doctor", "--json"])
    server = HealthServer(lambda: Runtime(settings), port=0)
    server.start()
    try:
        host, port = server.address
        status, body = _get(f"http://{host}:{port}/metrics")
        assert status == 200
        assert "cogwright_commands_total" in body
    finally:
        server.stop()


def test_an_unknown_path_is_not_found(cli_env: Path) -> None:
    settings = Settings.from_env()
    server = HealthServer(lambda: Runtime(settings), port=0)
    server.start()
    try:
        host, port = server.address
        with pytest.raises(urllib.error.HTTPError) as refused:
            _get(f"http://{host}:{port}/nope")
        assert refused.value.code == 404
        refused.value.close()
    finally:
        server.stop()


def test_a_broken_database_makes_the_probe_unhealthy(tmp_path: Path) -> None:
    broken = tmp_path / "not-a-database.db"
    broken.write_text("this is not sqlite")
    settings = Settings(db_path=broken, actor="ops", log_level="error")
    server = HealthServer(lambda: Runtime(settings), port=0)
    server.start()
    try:
        host, port = server.address
        with pytest.raises(urllib.error.HTTPError) as refused:
            _get(f"http://{host}:{port}/health")
        assert refused.value.code == 503
        refused.value.close()
    finally:
        server.stop()


def test_the_serve_command_builds_the_surface_from_its_settings(cli_env: Path) -> None:
    import click

    from cogwright.cli.commands.serve import build_server
    from cogwright.cli.main import cli

    context = click.Context(cli)
    context.obj = Settings.from_env()
    server = build_server(context, host="127.0.0.1", port=0)
    host, port = server.address
    server.start()
    try:
        assert _get(f"http://{host}:{port}/health")[0] == 200
    finally:
        server.stop()


def test_every_command_is_counted_under_its_own_label(cli_env: Path) -> None:
    assert command_label(None) == "none"
    assert command_label(["--json", "report", "jobs"]) == "report.jobs"
    assert command_label(["doctor"]) == "doctor"
    # An option's value is not a command: the label has to name what ran.
    assert command_label(["--db", "/srv/cogwright.db", "customer", "list"]) == "customer.list"
    assert command_label(["--actor", "ops", "customer", "create", "--code", "ACME"]) == (
        "customer.create"
    )
    assert command_label(["--version"]) == "none"
    invoke(["doctor", "--json"])
    text = render_metrics().decode()
    assert 'command="doctor"' in text


def test_the_serve_command_announces_the_address_it_bound(
    cli_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from click.testing import CliRunner

    import cogwright.cli.commands.serve as serve_module

    class _Fake:
        def __init__(self, *_: object, **__: object) -> None:
            self.address = ("127.0.0.1", 9999)

        def serve_forever(self) -> None:
            return None

        def stop(self) -> None:  # pragma: no cover - only on a signal
            return None

    monkeypatch.setattr(serve_module, "HealthServer", _Fake)
    import click

    context = click.Context(serve_module.serve_command)
    context.obj = Settings.from_env()
    result = CliRunner().invoke(serve_module.serve_command, ["--port", "9999"], obj=context.obj)
    assert "serving health and metrics on http://127.0.0.1:9999" in result.output


def test_an_unexpected_failure_exits_two_with_a_reference(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A crash is still an answer: exit 2, a reference, and the traceback in the log."""

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr("cogwright.domain.customers.CustomerService.list", boom)
    assert invoke(["customer", "list"]) == 2
    # The traceback goes to the log first, so the answer is the JSON that follows it.
    stderr = capsys.readouterr().err
    payload = json.loads(stderr[stderr.index("{") :])
    assert payload["error"] == "internal_error"
    assert payload["exit_status"] == 2
    assert payload["context"]["reference"].startswith("01")
    assert "traceback" in payload["message"]


def test_a_crash_is_stored_where_the_report_can_find_it(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reference printed on stderr is the one `report crashes` lists."""

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr("cogwright.domain.customers.CustomerService.list", boom)
    assert invoke(["customer", "list"]) == 2
    stderr = capsys.readouterr().err
    reference = json.loads(stderr[stderr.index("{") :])["context"]["reference"]

    assert invoke(["report", "crashes", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [row["reference"] for row in rows] == [reference]
    assert rows[0]["command"] == "customer.list"
    assert "kaboom" in rows[0]["message"]

    assert invoke(["report", "crashes"]) == 0
    assert reference in capsys.readouterr().out


def test_no_dsn_means_no_reporter() -> None:
    assert install_error_reporting("", release="1.0.0", environment="test") is None


def test_a_configured_reporter_sends_the_event_through_the_transport() -> None:
    """The same code path a real deployment takes, with a transport that records."""
    events: list[object] = []

    class RecordingTransport(Transport):
        """A transport that keeps the envelope instead of posting it anywhere."""

        def __init__(self) -> None:
            super().__init__({"dsn": "https://key@example.invalid/1"})

        def capture_envelope(self, envelope: object) -> None:
            events.append(envelope)

    reporter = install_error_reporting(
        "https://key@example.invalid/1",
        release="1.0.0",
        environment="test",
        transport=RecordingTransport(),
    )
    assert reporter is not None
    reporter.capture(RuntimeError("boom"), command="report.margin", actor="ops")
    reporter.flush()
    assert len(events) == 1, "the crash never left the process"
    envelope = cast(Any, events[0])
    assert envelope.items[0].headers["type"] == "event"


def test_a_modelled_refusal_is_not_a_crash() -> None:
    from cogwright.specs.errors import RuleViolationError

    assert is_crash(RuntimeError("boom")) is True
    assert is_crash(RuleViolationError("not allowed")) is False


def test_the_crash_handler_reports_when_a_dsn_is_configured(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wiring the deployment takes: a DSN in the environment, a crash, one event."""
    events: list[object] = []

    class RecordingTransport(Transport):
        def __init__(self) -> None:
            super().__init__({"dsn": "https://key@example.invalid/1"})

        def capture_envelope(self, envelope: object) -> None:
            events.append(envelope)

    monkeypatch.setenv("COGWRIGHT_SENTRY_DSN", "https://key@example.invalid/1")
    real_install = install_error_reporting

    def install_with_recorder(dsn: str, **kwargs: Any) -> Any:
        return real_install(dsn, **{**kwargs, "transport": RecordingTransport()})

    monkeypatch.setattr("cogwright.cli.telemetry.install_error_reporting", install_with_recorder)

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr("cogwright.domain.customers.CustomerService.list", boom)
    assert invoke(["customer", "list"]) == 2
    capsys.readouterr()
    assert len(events) == 1


def test_a_scrape_sees_commands_run_by_another_process(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The counters live in the file, so the serve process is not blind to the CLI."""
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    invoke(["customer", "list"])
    capsys.readouterr()

    # A second process: its own Database handle, the same file.
    other = Database(DatabaseConfig(path=cli_env))
    other.open()
    try:
        body = render_from(other).decode()
    finally:
        other.close()
    assert 'cogwright_commands_total{command="customer.list",status="0"} 1' in body
    assert 'cogwright_commands_total{command="customer.create",status="0"} 1' in body
    assert "cogwright_command_seconds_total" in body


def test_the_metrics_endpoint_serves_the_counters_from_the_file(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    invoke(["customer", "list"])
    capsys.readouterr()
    settings = Settings.from_env()
    server = HealthServer(lambda: Runtime(settings), port=0)
    server.start()
    try:
        host, port = server.address
        with urllib.request.urlopen(f"http://{host}:{port}/metrics", timeout=5) as answer:
            body = answer.read().decode()
    finally:
        server.stop()
    assert 'cogwright_commands_total{command="customer.list",status="0"} 1' in body


def test_a_counter_that_cannot_be_written_does_not_fail_the_command(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("the counter is unwritable")

    monkeypatch.setattr("cogwright.cli.telemetry.record", boom)
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert invoke(["customer", "list"]) == 0


def test_a_monitor_that_cannot_be_reached_does_not_turn_one_failure_into_two(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreachable(*args: object, **kwargs: object) -> None:
        raise RuntimeError("the monitor is down")

    monkeypatch.setenv("COGWRIGHT_SENTRY_DSN", "https://key@example.invalid/1")
    monkeypatch.setattr("cogwright.cli.telemetry.install_error_reporting", unreachable)

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr("cogwright.domain.customers.CustomerService.list", boom)
    assert invoke(["customer", "list"]) == 2
    stderr = capsys.readouterr().err
    assert '"error": "internal_error"' in stderr


def test_the_counter_lands_in_the_file_the_command_was_told_to_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--db`` wins over the environment, and the counter has to follow it.

    A counter written to the environment's file is invisible to the process that serves
    ``/metrics`` from the file the operator named.
    """
    chosen = tmp_path / "named.db"
    elsewhere = tmp_path / "environment.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(elsewhere))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")

    invoke(["--db", str(chosen), "customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()

    with Database(DatabaseConfig(path=chosen)) as database:
        rows = database.query("SELECT command, status FROM command_metrics", ())
    assert ("customer.create", 0) in [(str(row["command"]), int(row["status"])) for row in rows]
    assert not elsewhere.exists(), "the environment's file must not be created to count the run"


def test_a_crash_is_stored_in_the_file_the_command_was_told_to_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    chosen = tmp_path / "named.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "environment.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr("cogwright.domain.customers.CustomerService.list", boom)
    assert invoke(["--db", str(chosen), "customer", "list"]) == 2
    capsys.readouterr()

    with Database(DatabaseConfig(path=chosen)) as database:
        rows = database.query("SELECT command, message FROM crashes", ())
    assert [(str(row["command"]), str(row["message"])) for row in rows] == [
        ("customer.list", "RuntimeError: kaboom")
    ]


def test_the_console_entry_point_counts_the_command_the_operator_typed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`main()` passes no arguments, so the label has to come from sys.argv.

    Every test passes its arguments explicitly, so every test saw the right label while
    every real run was counted as "none".
    """
    chosen = tmp_path / "console.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "environment.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    monkeypatch.setattr(sys, "argv", ["cogwright", "--db", str(chosen), "doctor", "--json"])

    with pytest.raises(SystemExit) as exit_status:
        main()

    assert exit_status.value.code == 0
    with Database(DatabaseConfig(path=chosen)) as database:
        rows = database.query("SELECT command, runs FROM command_metrics")
    assert [(str(row["command"]), int(row["runs"])) for row in rows] == [("doctor", 1)]


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGTERM to send a process")
def test_the_server_stops_on_a_sigterm_like_a_container_sends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SIGTERM is how a container stops a service; the answer is a clean stop, not 143."""
    import signal
    import subprocess
    import time

    database = tmp_path / "serve.db"
    environment = {
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
        "COGWRIGHT_DB": str(database),
        "COGWRIGHT_LOG_LEVEL": "error",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "cogwright", "serve", "--port", "8123"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=environment,
    )
    try:
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8123/health", timeout=1).read()
                break
            except OSError:
                time.sleep(0.1)
        process.send_signal(signal.SIGTERM)
        out, err = process.communicate(timeout=10)
    finally:
        if process.poll() is None:
            process.kill()

    assert process.returncode == 0, err
    assert "stopped" in out
