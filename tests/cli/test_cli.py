"""The command line end to end: text, JSON and the exit-code contract."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from typing import Any

import pytest

from cogwright import __version__
from cogwright.cli.main import invoke


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "cogwright.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(database))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    return database


def _json_out(capsys: pytest.CaptureFixture[str]) -> Any:
    """The JSON document the last command wrote to stdout."""
    captured = capsys.readouterr()
    return json.loads(captured.out)


def test_version_is_reported_without_a_database(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["--version"]) == 0
    assert __version__ in capsys.readouterr().out
    assert not cli_env.exists()


def test_help_lists_the_command_groups(capsys: pytest.CaptureFixture[str]) -> None:
    assert invoke(["--help"]) == 0
    output = capsys.readouterr().out
    for group in ("customer", "site", "equipment", "doctor"):
        assert group in output


def test_create_then_list_a_customer(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"]) == 0
    created = _json_out(capsys)
    assert created["code"] == "ACME"
    assert created["created_at"].endswith("Z")

    assert invoke(["customer", "list"]) == 0
    table = capsys.readouterr().out
    assert "ACME" in table
    assert "Acme Water" in table


def test_a_job_cannot_find_nothing_beside_a_fault(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The refusal reaches the operator as a rule violation, not as a stack trace."""
    from tests.cli import support

    support._account(capsys)
    invoke(["work-order", "open", "--unit", "SN-1", "--fault", "noisy", "--json"])
    order = json.loads(capsys.readouterr().out)["number"]
    invoke(
        [
            "work-order",
            "finding",
            order,
            "--code",
            "seal_leak",
            "--severity",
            "moderate",
            "--description",
            "weeping at the gland",
        ]
    )
    capsys.readouterr()

    assert (
        invoke(
            [
                "work-order",
                "finding",
                order,
                "--code",
                "no_fault_found",
                "--severity",
                "minor",
                "--description",
                "nothing wrong after all",
            ]
        )
        == 1
    )
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "rule_violation"


def test_a_database_from_a_newer_build_exits_two(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A file a newer release wrote is refused before the first command writes to it."""
    from cogwright.store.database import Database, DatabaseConfig
    from cogwright.store.migrations import MIGRATIONS

    database = Database(DatabaseConfig(path=cli_env))
    database.open()
    database.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            applied_at  TEXT NOT NULL
        )
        """
    )
    database.execute(
        "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
        (MIGRATIONS[-1].version + 1, "from_the_future", "2027-01-01T00:00:00+00:00"),
    )
    database.close()

    assert invoke(["customer", "list", "--json"]) == 2
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "storage_error"
    assert failure["context"]["database_version"] == MIGRATIONS[-1].version + 1


def test_an_empty_listing_exits_one(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert invoke(["customer", "list", "--json"]) == 1
    assert _json_out(capsys) == []


def test_show_accepts_a_code_or_an_id(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    customer_id = _json_out(capsys)["id"]
    assert invoke(["customer", "show", "acme", "--json"]) == 0
    assert _json_out(capsys)["id"] == customer_id
    assert invoke(["customer", "show", customer_id]) == 0
    assert customer_id in capsys.readouterr().out


def test_a_missing_record_exits_two_with_a_json_error(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["customer", "show", "MISSING", "--json"]) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "not_found"
    assert error["exit_status"] == 2


def test_a_duplicate_code_exits_two(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert invoke(["customer", "create", "--code", "ACME", "--name", "Other"]) == 2
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "conflict"


def test_a_write_without_an_actor_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("COGWRIGHT_ACTOR")
    assert invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "validation_error"


def test_an_unknown_option_is_a_usage_error(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["customer", "create", "--nope"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_update_changes_the_name(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    customer_id = _json_out(capsys)["id"]
    assert invoke(["customer", "update", customer_id, "--name", "Acme Holdings", "--json"]) == 0
    assert _json_out(capsys)["name"] == "Acme Holdings"


def test_delete_needs_confirmation(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    customer_id = _json_out(capsys)["id"]
    monkeypatch.setattr("sys.stdin", io.StringIO("n\n"))
    assert invoke(["customer", "delete", customer_id]) == 130
    assert invoke(["customer", "delete", customer_id, "--yes"]) == 0
    assert invoke(["customer", "show", customer_id]) == 2


def test_doctor_reports_a_healthy_database(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert invoke(["doctor", "--json"]) == 0
    report = _json_out(capsys)
    assert report["ok"] is True
    assert report["schema_version"] == 22
    assert report["pending_migrations"] == []
    assert report["audit"] == {"entries": 1, "ok": True, "first_broken_id": None}
    assert report["counts"]["customers"] == 1
    assert report["counts"]["condition_readings"] == 0
    if os.name != "nt":  # Windows keeps access in lists, not in mode bits
        assert report["mode"] == "0o600"


def test_doctor_text_summary_names_the_checks(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["doctor"]) == 0
    output = capsys.readouterr().out
    assert "audit chain" in output
    assert "healthy" in output


def test_site_and_equipment_flow(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert (
        invoke(
            [
                "site",
                "create",
                "--customer",
                "ACME",
                "--code",
                "MAIN",
                "--name",
                "Main plant",
                "--country",
                "eg",
                "--city",
                "Asyut",
                "--timezone",
                "Africa/Cairo",
                "--json",
            ]
        )
        == 0
    )
    site = _json_out(capsys)
    assert site["country"] == "EG"

    assert (
        invoke(
            [
                "equipment",
                "model-register",
                "--manufacturer",
                "Grundfos",
                "--model-code",
                "NK-65",
                "--service-interval",
                "4000",
                "--power-watts",
                "15000",
                "--bore-mm",
                "65.5",
                "--json",
            ]
        )
        == 0
    )
    model = _json_out(capsys)
    assert model["bearing_bore_hundredths_mm"] == 6550

    assert (
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site["id"],
                "--serial",
                "SN-1001",
                "--tag",
                "P-101",
                "--commissioned",
                "2025-06-01",
                "--json",
            ]
        )
        == 0
    )
    unit = _json_out(capsys)
    assert unit["commissioned_at"] == "2025-06-01T00:00:00.000Z"

    assert invoke(["equipment", "unit-meter", "SN-1001", "--hours", "1200.5", "--json"]) == 0
    assert _json_out(capsys)["running"]["rendered"] == "1200.50"

    assert invoke(["equipment", "service-due", "SN-1001", "--json"]) == 0
    due = _json_out(capsys)
    assert due["service_due_at"]["rendered"] == "4000.00"
    assert due["remaining"]["rendered"] == "2799.50"

    assert invoke(["equipment", "unit-status", "SN-1001", "--status", "in_shop", "--json"]) == 0
    assert _json_out(capsys)["status"] == "in_shop"

    assert invoke(["site", "list", "--customer", "ACME"]) == 0
    assert "MAIN" in capsys.readouterr().out


def test_a_meter_reading_below_the_last_one_exits_one(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
        ]
    )
    invoke(
        ["equipment", "unit-register", "--model", "NK-65", "--site", site["id"], "--serial", "SN-1"]
    )
    invoke(["equipment", "unit-meter", "SN-1", "--hours", "500"])
    capsys.readouterr()
    assert invoke(["equipment", "unit-meter", "SN-1", "--hours", "499"]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "rule_violation"

    assert invoke(["equipment", "unit-status", "SN-1", "--status", "scrapped"]) == 0
    capsys.readouterr()
    assert invoke(["equipment", "unit-meter", "SN-1", "--hours", "600"]) == 1
    assert "cannot be metered" in json.loads(capsys.readouterr().err)["message"]
    assert invoke(["equipment", "unit-status", "SN-1", "--status", "in_shop"]) == 1
    assert json.loads(capsys.readouterr().err)["error"] == "rule_violation"


def test_an_impossible_bore_is_refused(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        invoke(
            [
                "equipment",
                "model-register",
                "--manufacturer",
                "X",
                "--model-code",
                "Y-1",
                "--service-interval",
                "100",
                "--bore-mm",
                "1.005",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"] == "validation_error"


def test_model_list_reports_an_empty_registry(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["equipment", "model-list", "--json"]) == 1
    assert _json_out(capsys) == []
    assert invoke(["equipment", "model-list"]) == 1
    assert json.loads(capsys.readouterr().err)["error"] == "no_result"


def test_model_list_prints_a_table_and_json(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--speed-rpm",
            "1450",
        ]
    )
    capsys.readouterr()
    assert invoke(["equipment", "model-list"]) == 0
    assert "NK-65" in capsys.readouterr().out
    assert invoke(["equipment", "model-list", "--json"]) == 0
    assert _json_out(capsys)[0]["model_code"] == "NK-65"


def test_site_show_and_empty_listing(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert invoke(["site", "list", "--customer", "ACME", "--json"]) == 1
    assert _json_out(capsys) == []
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    assert invoke(["site", "show", site["id"], "--json"]) == 0
    assert _json_out(capsys)["code"] == "MAIN"
    assert invoke(["site", "show", site["id"]]) == 0
    assert "Main" in capsys.readouterr().out


def test_unit_show_and_service_due_text(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json_out(capsys)
    assert (
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site["id"],
                "--serial",
                "SN-1",
                "--json",
            ]
        )
        == 0
    )
    assert _json_out(capsys)["serial_number"] == "SN-1"
    assert invoke(["equipment", "unit-show", "SN-1"]) == 0
    assert "SN-1" in capsys.readouterr().out
    assert invoke(["equipment", "service-due", "SN-1"]) == 0
    assert "4000.00" in capsys.readouterr().out


def test_the_work_order_flow_end_to_end(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site["id"],
            "--serial",
            "SN-1",
            "--commissioned",
            "2026-01-04",
            "--warranty-months",
            "24",
            "--json",
        ]
    )
    _json_out(capsys)

    assert invoke(["work-order", "open", "--unit", "SN-1", "--fault", "noisy", "--json"]) == 0
    order = _json_out(capsys)
    assert order["number"] == "WO-2026-00001"
    assert order["warranty_outcome"] == "in_warranty"

    assert invoke(["equipment", "unit-show", "SN-1", "--json"]) == 0
    assert _json_out(capsys)["status"] == "in_shop"

    assert (
        invoke(
            [
                "work-order",
                "finding",
                "WO-2026-00001",
                "--code",
                "bearing_wear",
                "--severity",
                "major",
                "--description",
                "rough bearing",
                "--json",
            ]
        )
        == 0
    )
    finding = _json_out(capsys)
    assert finding["work_order"]["state"] == "intake"
    assert finding["finding"]["recorded_by"] == "ops"

    assert invoke(["work-order", "findings", "WO-2026-00001", "--json"]) == 0
    assert len(_json_out(capsys)) == 1

    assert invoke(["work-order", "diagnose", "WO-2026-00001", "--json"]) == 0
    assert _json_out(capsys)["state"] == "diagnosed"

    # A job is quoted by billing the work, not by moving it: the state claims a document.
    assert invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"]) == 0
    capsys.readouterr()
    assert (
        invoke(
            [
                "billing",
                "labour",
                "WO-2026-00001",
                "--technician",
                "tech.ahmed",
                "--class",
                "standard",
                "--hours",
                "1",
                "--on",
                "2026-03-03",
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert invoke(["billing", "quote", "WO-2026-00001", "--json"]) == 0
    assert _json_out(capsys)["state"] == "issued"
    assert invoke(["work-order", "show", "WO-2026-00001", "--json"]) == 0
    assert _json_out(capsys)["state"] == "quoted"

    assert invoke(["work-order", "hold", "WO-2026-00001", "--reason", "awaiting PO", "--json"]) == 0
    assert _json_out(capsys)["held_from_state"] == "quoted"

    assert invoke(["work-order", "resume", "WO-2026-00001", "--json"]) == 0
    assert _json_out(capsys)["state"] == "quoted"

    assert invoke(["work-order", "list", "--state", "quoted"]) == 0
    assert "WO-2026-00001" in capsys.readouterr().out


def test_an_illegal_move_exits_one_with_the_allowed_states(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site["id"],
            "--serial",
            "SN-2",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(["work-order", "open", "--unit", "SN-2", "--json"])
    _json_out(capsys)
    assert invoke(["work-order", "move", "WO-2026-00001", "--to", "released"]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["context"]["allowed"] == ["cancelled", "intake"]


def test_an_empty_work_order_listing_exits_one(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["work-order", "list"]) == 1
    assert json.loads(capsys.readouterr().err)["error"] == "no_result"


def test_work_order_text_outputs(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site["id"],
            "--serial",
            "SN-3",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(["work-order", "open", "--unit", "SN-3", "--fault", "leak", "--json"])
    _json_out(capsys)

    assert (
        invoke(
            [
                "work-order",
                "finding",
                "WO-2026-00001",
                "--code",
                "seal_leak",
                "--severity",
                "moderate",
                "--description",
                "weeping gland",
            ]
        )
        == 0
    )
    assert "seal_leak" in capsys.readouterr().out
    assert invoke(["work-order", "findings", "WO-2026-00001"]) == 0
    assert "weeping gland" in capsys.readouterr().out
    assert invoke(["work-order", "show", "WO-2026-00001"]) == 0
    assert "WO-2026-00001" in capsys.readouterr().out
    assert invoke(["work-order", "list", "--customer", "ACME"]) == 0
    assert "intake" in capsys.readouterr().out


def test_findings_on_a_fresh_job_report_no_result(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site["id"],
            "--serial",
            "SN-4",
            "--json",
        ]
    )
    _json_out(capsys)
    invoke(["work-order", "open", "--unit", "SN-4", "--json"])
    _json_out(capsys)
    assert invoke(["work-order", "findings", "WO-2026-00001"]) == 1
    error = json.loads(capsys.readouterr().err)
    assert error["error"] == "no_result"
    assert error["context"]["number"] == "WO-2026-00001"


def test_an_impossible_commissioning_date_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json_out(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json_out(capsys)
    assert (
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site["id"],
                "--serial",
                "SN-9",
                "--commissioned",
                "2025-13-40",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"] == "validation_error"
    assert (
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site["id"],
                "--serial",
                "SN-9",
                "--commissioned",
                "01/06/2025",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"] == "validation_error"


def test_doctor_reports_a_broken_audit_chain(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import sqlite3

    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json_out(capsys)
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE audit_log SET payload = '{}'")
    connection.commit()
    connection.close()
    assert invoke(["doctor", "--json"]) == 1
    report = _json_out(capsys)
    assert report["ok"] is False
    assert report["audit"]["ok"] is False
    assert report["audit"]["first_broken_id"] == 1


def test_an_invalid_choice_is_a_usage_error(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        invoke(
            ["customer", "create", "--code", "ACME", "--name", "Acme Water", "--terms", "weekly"]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_the_account_list_can_show_what_each_owes(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Who owes what, biggest first, from the same balance the ageing report computes."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["customer", "list", "--with-balance", "--json"]) == 0
    rows = _json_out(capsys)
    assert [row["code"] for row in rows] == ["ACME"]
    assert rows[0]["owes"]["minor"] > 0

    assert invoke(["customer", "list", "--with-balance"]) == 0
    printed = capsys.readouterr().out
    assert "OWES" in printed
    assert "ACME" in printed

    assert invoke(["customer", "list", "--min-owed", "9999.00"]) == 1
    assert "no account owes that much" in capsys.readouterr().err
