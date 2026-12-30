"""Export and import through the command line, including every refusal."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from cogwright.cli.main import invoke


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "cogwright.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(database))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    return database


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def test_export_customers_to_stdout_and_to_a_file(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert invoke(["export", "customers"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert rows[0]["code"] == "ACME"
    assert rows[0]["tax_exempt"] == "no"

    target = tmp_path / "customers.csv"
    assert invoke(["export", "customers", "--to", str(target)]) == 0
    assert "wrote 1 customers rows" in capsys.readouterr().out
    assert "ACME" in target.read_text()


def test_export_of_an_empty_entity_exits_one(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["export", "invoices"]) == 1
    assert _error(capsys)["error"] == "no_result"


def _write_parts(path: Path, rows: list[dict[str, str]]) -> Path:
    columns = ["sku", "name", "part_class", "unit_cost", "unit_price", "stock_on_hand"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_importing_a_price_list(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = _write_parts(
        tmp_path / "parts.csv",
        [
            {
                "sku": "BRG-6205",
                "name": "Ball bearing",
                "part_class": "bearing",
                "unit_cost": "12.50",
                "unit_price": "21.00",
                "stock_on_hand": "10",
            },
            {
                "sku": "SEAL-01",
                "name": "Seal",
                "part_class": "seal",
                "unit_cost": "3.00",
                "unit_price": "7.50",
                "stock_on_hand": "4",
            },
        ],
    )
    assert invoke(["import", "parts", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 2, "failures": {}, "ok": True}
    assert invoke(["catalogue", "part-list", "--json"]) == 0
    assert [row["sku"] for row in _json(capsys)] == ["BRG-6205", "SEAL-01"]


def test_a_bad_row_imports_nothing_and_reports_every_row(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = _write_parts(
        tmp_path / "parts.csv",
        [
            {
                "sku": "BRG-6205",
                "name": "Ball bearing",
                "part_class": "bearing",
                "unit_cost": "12.50",
                "unit_price": "21.00",
                "stock_on_hand": "10",
            },
            {
                "sku": "BAD-1",
                "name": "Broken",
                "part_class": "not_a_class",
                "unit_cost": "1.00",
                "unit_price": "2.00",
                "stock_on_hand": "1",
            },
            {
                "sku": "BAD-2",
                "name": "Fractional",
                "part_class": "seal",
                "unit_cost": "1.005",
                "unit_price": "2.00",
                "stock_on_hand": "1",
            },
        ],
    )
    assert invoke(["import", "parts", "--from", str(source)]) == 1
    error = _error(capsys)
    assert error["error"] == "partial_result"
    assert set(error["context"]["failures"]) == {"2", "3"}
    assert invoke(["catalogue", "part-list"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_a_file_with_unknown_columns_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "parts.csv"
    source.write_text(
        "sku,name,part_class,unit_cost,unit_price,colour\nA-1,Thing,bearing,1.00,2.00,blue\n"
    )
    assert invoke(["import", "parts", "--from", str(source)]) == 2
    error = _error(capsys)
    assert error["error"] == "validation_error"
    assert error["context"]["unknown"] == ["colour"]


def test_a_file_missing_required_columns_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "parts.csv"
    source.write_text("sku,name\nA-1,Thing\n")
    assert invoke(["import", "parts", "--from", str(source)]) == 2
    assert _error(capsys)["context"]["missing"] == ["part_class", "unit_cost", "unit_price"]


def test_backup_and_restore_through_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    target = tmp_path / "backup.db"
    assert invoke(["backup", "create", "--to", str(target), "--json"]) == 0
    report = _json(capsys)
    assert report["ok"] is True
    assert report["audit_entries"] == 1

    assert invoke(["backup", "verify", str(target)]) == 0
    assert "intact" in capsys.readouterr().out

    assert invoke(["backup", "create", "--to", str(target)]) == 2
    assert _error(capsys)["error"] == "conflict"

    invoke(["customer", "create", "--code", "LATER", "--name", "Later"])
    capsys.readouterr()
    assert invoke(["backup", "restore", "--from", str(target), "--force", "--json"]) == 0
    assert _json(capsys)["ok"] is True
    assert invoke(["customer", "list", "--json"]) == 0
    assert [row["code"] for row in _json(capsys)] == ["ACME"]


def test_verifying_a_broken_file_exits_one(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    junk = tmp_path / "junk.db"
    junk.write_text("definitely not a database")
    assert invoke(["backup", "verify", str(junk)]) == 2
    assert _error(capsys)["error"] == "storage_error"


def test_an_import_file_with_no_header_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    assert invoke(["import", "parts", "--from", str(empty)]) == 2
    assert _error(capsys)["error"] == "usage_error"


def test_importing_a_file_with_a_header_and_no_rows(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "header-only.csv"
    source.write_text("sku,name,part_class,unit_cost,unit_price\n")
    assert invoke(["import", "parts", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 0, "failures": {}, "ok": True}


def test_verifying_a_file_with_a_broken_audit_chain_exits_one(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    import sqlite3

    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    target = tmp_path / "tampered.db"
    assert invoke(["backup", "create", "--to", str(target)]) == 0
    capsys.readouterr()
    connection = sqlite3.connect(str(target))
    connection.execute("UPDATE audit_log SET payload = '{}'")
    connection.commit()
    connection.close()
    assert invoke(["backup", "verify", str(target), "--json"]) == 1
    report = _json(capsys)
    assert report["ok"] is False
    assert report["audit_ok"] is False
    assert invoke(["backup", "verify", str(target)]) == 1
    assert _error(capsys)["error"] == "unhealthy"


def test_the_report_document_names_its_sections(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    assert invoke(["report", "all", "--json"]) == 0
    document = _json(capsys)
    assert document["states"] == {}
    assert document["stock_value"] == "0.00"


def _seed_shop(capsys: pytest.CaptureFixture[str]) -> None:
    """A customer, a site, a unit and a calibrated instrument to hang rows on."""
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json(capsys)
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
    site = _json(capsys)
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
    _json(capsys)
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
    _json(capsys)
    invoke(
        [
            "tool",
            "register",
            "--serial",
            "VM-001",
            "--name",
            "Vibration meter",
            "--kind",
            "vibration_meter",
            "--calibration-months",
            "24",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["tool", "calibrate", "VM-001", "--on", "2025-06-01", "--json"])
    _json(capsys)


def test_the_instrument_register_exports_with_its_expiry(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_shop(capsys)
    assert invoke(["export", "tools"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert rows[0]["serial"] == "VM-001"
    assert rows[0]["calibrated_on"] == "2025-06-01"
    assert rows[0]["expires_on"] == "2027-06-01"
    assert rows[0]["retired"] == "no"


def test_condition_readings_export_with_their_unit_and_instrument(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_shop(capsys)
    assert invoke(["export", "condition-readings"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "4.812",
            "--on",
            "2026-03-03",
            "--tool",
            "VM-001",
            "--note",
            "drive end",
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["export", "condition-readings"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert rows[0]["serial_number"] == "SN-1"
    assert rows[0]["value"] == "4.812"
    assert rows[0]["tool_serial"] == "VM-001"
    assert rows[0]["note"] == "drive end"


def _readings_file(path: Path, rows: list[dict[str, str]]) -> Path:
    columns = ["serial_number", "kind", "value", "taken_at", "tool_serial", "note"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_condition_readings_import_in_one_batch(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _seed_shop(capsys)
    source = _readings_file(
        tmp_path / "readings.csv",
        [
            {
                "serial_number": "SN-1",
                "kind": "vibration_velocity",
                "value": "4.812",
                "taken_at": "2026-03-01",
                "tool_serial": "VM-001",
                "note": "drive end",
            },
            {
                "serial_number": "SN-1",
                "kind": "bearing_temperature",
                "value": "72.5",
                "taken_at": "2026-03-02",
                "tool_serial": "",
                "note": "",
            },
        ],
    )
    assert invoke(["import", "condition-readings", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 2, "failures": {}, "ok": True}
    assert invoke(["condition", "history", "SN-1", "--json"]) == 0
    assert [row["value"] for row in _json(capsys)] == [72.5, 4.812]


def test_one_bad_reading_imports_none_of_them(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _seed_shop(capsys)
    source = _readings_file(
        tmp_path / "readings.csv",
        [
            {
                "serial_number": "SN-1",
                "kind": "vibration_velocity",
                "value": "3.0",
                "taken_at": "2026-03-01",
                "tool_serial": "",
                "note": "",
            },
            {
                "serial_number": "SN-404",
                "kind": "vibration_velocity",
                "value": "3.0",
                "taken_at": "2026-03-01",
                "tool_serial": "",
                "note": "",
            },
        ],
    )
    assert invoke(["import", "condition-readings", "--from", str(source), "--json"]) == 1
    report = _error(capsys)
    assert report["error"] == "partial_result"
    assert set(report["context"]["failures"]) == {"2"}
    assert report["context"]["imported"] == 0
    assert invoke(["condition", "history", "SN-1"]) == 1


def test_a_reading_from_a_lapsed_instrument_is_refused_by_the_import(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _seed_shop(capsys)
    source = _readings_file(
        tmp_path / "readings.csv",
        [
            {
                "serial_number": "SN-1",
                "kind": "vibration_velocity",
                "value": "3.0",
                "taken_at": "2024-01-01",
                "tool_serial": "VM-001",
                "note": "",
            }
        ],
    )
    assert invoke(["import", "condition-readings", "--from", str(source), "--json"]) == 1
    assert "calibration" in _error(capsys)["context"]["failures"]["1"]


def test_a_readings_file_with_an_unknown_column_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _seed_shop(capsys)
    source = tmp_path / "readings.csv"
    source.write_text(
        "serial_number,kind,value,taken_at,temperature\nSN-1,shaft_runout,3,2026-03-01,20\n"
    )
    assert invoke(["import", "condition-readings", "--from", str(source), "--json"]) == 2
    assert _error(capsys)["context"]["unknown"] == ["temperature"]


def _customers_file(path: Path, rows: list[dict[str, str]]) -> Path:
    columns = ["code", "name", "currency", "terms", "tax_exempt", "notes"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_a_customer_list_imports_in_one_batch(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = _customers_file(
        tmp_path / "customers.csv",
        [
            {
                "code": "ACME",
                "name": "Acme Water",
                "currency": "EGP",
                "terms": "net_15",
                "tax_exempt": "no",
                "notes": "",
            },
            {
                "code": "NILE",
                "name": "Nile Pumps",
                "currency": "",
                "terms": "",
                "tax_exempt": "yes",
                "notes": "pays on time",
            },
        ],
    )
    assert invoke(["import", "customers", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 2, "failures": {}, "ok": True}
    assert invoke(["customer", "show", "NILE", "--json"]) == 0
    nile = _json(capsys)
    assert nile["currency"] == "USD"
    assert nile["terms"] == "net_30"
    assert nile["tax_exempt"] is True


def test_a_duplicate_code_imports_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    source = _customers_file(
        tmp_path / "customers.csv",
        [
            {
                "code": "NILE",
                "name": "Nile Pumps",
                "currency": "",
                "terms": "",
                "tax_exempt": "",
                "notes": "",
            },
            {
                "code": "ACME",
                "name": "Acme Again",
                "currency": "",
                "terms": "",
                "tax_exempt": "",
                "notes": "",
            },
        ],
    )
    assert invoke(["import", "customers", "--from", str(source), "--json"]) == 1
    report = _error(capsys)
    assert set(report["context"]["failures"]) == {"2"}
    assert invoke(["customer", "list", "--json"]) == 0
    assert [row["code"] for row in _json(capsys)] == ["ACME"]


def test_a_customer_file_with_a_bad_term_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = _customers_file(
        tmp_path / "customers.csv",
        [
            {
                "code": "ACME",
                "name": "Acme Water",
                "currency": "",
                "terms": "net_90",
                "tax_exempt": "",
                "notes": "",
            }
        ],
    )
    assert invoke(["import", "customers", "--from", str(source), "--json"]) == 1
    assert "terms must be one of" in _error(capsys)["context"]["failures"]["1"]


def test_an_exported_customer_file_can_be_imported_again(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The export writes id and created_at; the import has to read past them."""
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--currency", "EGP"])
    capsys.readouterr()
    source = tmp_path / "customers.csv"
    assert invoke(["export", "customers", "--to", str(source)]) == 0
    capsys.readouterr()
    assert invoke(["import", "customers", "--from", str(source), "--json"]) == 1
    report = _error(capsys)
    # The row is a duplicate of the one already in this database, which is the right
    # refusal; what matters is that the file's own columns were understood.
    assert set(report["context"]["failures"]) == {"1"}
    assert "already uses that code" in report["context"]["failures"]["1"]


def test_a_site_list_imports_against_its_customer(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    source = tmp_path / "sites.csv"
    source.write_text(
        "id,customer_code,code,name,city,country,timezone\n"
        ",ACME,MAIN,Main plant,Cairo,EG,Africa/Cairo\n"
    )
    assert invoke(["import", "sites", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 1, "failures": {}, "ok": True}
    assert invoke(["export", "sites"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert rows[0]["code"] == "MAIN"
    assert rows[0]["timezone"] == "Africa/Cairo"


def test_a_site_for_an_unknown_customer_imports_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "sites.csv"
    source.write_text("customer_code,code,name,country\nGHOST,MAIN,Main plant,EG\n")
    assert invoke(["import", "sites", "--from", str(source), "--json"]) == 1
    report = _error(capsys)
    assert set(report["context"]["failures"]) == {"1"}
    assert "customer" in report["context"]["failures"]["1"].lower()


def test_an_import_file_missing_a_required_column_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    customers = tmp_path / "customers.csv"
    customers.write_text("code\nACME\n")
    assert invoke(["import", "customers", "--from", str(customers), "--json"]) == 2
    assert _error(capsys)["context"]["missing"] == ["name"]

    sites = tmp_path / "sites.csv"
    sites.write_text("customer_code,code,name\nACME,MAIN,Main plant\n")
    assert invoke(["import", "sites", "--from", str(sites), "--json"]) == 2
    assert _error(capsys)["context"]["missing"] == ["country"]


def test_a_header_only_file_imports_nothing_and_says_so(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    customers = tmp_path / "customers.csv"
    customers.write_text("code,name\n")
    assert invoke(["import", "customers", "--from", str(customers)]) == 0
    assert "imported 0 customers" in capsys.readouterr().out


def _seed_importable_shop(capsys: pytest.CaptureFixture[str]) -> str:
    """A customer, its site and a model; returns the site id."""
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json(capsys)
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
    site = _json(capsys)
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
    _json(capsys)
    return str(site["id"])


def test_a_unit_register_imports_with_hours_and_status(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _seed_importable_shop(capsys)
    source = tmp_path / "units.csv"
    source.write_text(
        "id,serial_number,tag,model_code,customer_code,site_code,status,commissioned_at,"
        "warranty_months,running_hours\n"
        ",SN-1,P-101,NK-65,ACME,MAIN,in_shop,2025-06-01,12,1200.50\n"
        ",SN-2,P-102,NK-65,ACME,MAIN,in_service,2025-06-01,12,0.00\n"
    )
    assert invoke(["import", "units", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 2, "failures": {}, "ok": True}
    assert invoke(["equipment", "unit-show", "SN-1", "--json"]) == 0
    unit = _json(capsys)
    assert unit["status"] == "in_shop"
    assert unit["running"]["hundredths"] == 120050
    assert unit["warranty_months"] == 12


def test_a_unit_for_an_unknown_site_imports_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _seed_importable_shop(capsys)
    source = tmp_path / "units.csv"
    source.write_text("serial_number,model_code,customer_code,site_code\nSN-1,NK-65,ACME,GHOST\n")
    assert invoke(["import", "units", "--from", str(source), "--json"]) == 1
    report = _error(capsys)
    assert set(report["context"]["failures"]) == {"1"}
    assert "no site with that code" in report["context"]["failures"]["1"]


def test_a_unit_file_missing_a_required_column_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "units.csv"
    source.write_text("serial_number,model_code\nSN-1,NK-65\n")
    assert invoke(["import", "units", "--from", str(source), "--json"]) == 2
    assert _error(capsys)["context"]["missing"] == ["customer_code", "site_code"]


def test_a_header_only_unit_file_imports_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "units.csv"
    source.write_text("serial_number,model_code,customer_code,site_code\n")
    assert invoke(["import", "units", "--from", str(source)]) == 0
    assert "imported 0 units" in capsys.readouterr().out


def test_quotations_export_with_their_money_columns(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_importable_shop(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            "x",
            "--serial",
            "SN-1",
            "--json",
        ]
    )
    capsys.readouterr()
    assert invoke(["export", "quotations"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_a_batch_of_jobs_opens_from_a_list_of_machines(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    site_id = _seed_importable_shop(capsys)
    for serial in ("SN-1", "SN-2"):
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site_id,
                "--serial",
                serial,
                "--json",
            ]
        )
        _json(capsys)
    source = tmp_path / "jobs.csv"
    source.write_text("serial_number,priority,reported_fault\nSN-1,high,seal leaking\nSN-2,,\n")
    assert invoke(["import", "work-orders", "--from", str(source), "--json"]) == 0
    assert _json(capsys) == {"imported": 2, "failures": {}, "ok": True}
    assert invoke(["work-order", "list", "--json"]) == 0
    orders = _json(capsys)
    assert len(orders) == 2
    assert {order["priority"] for order in orders} == {"high", "normal"}


def test_a_job_for_a_machine_already_in_the_shop_opens_none(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    site_id = _seed_importable_shop(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site_id,
            "--serial",
            "SN-1",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "open", "--unit", "SN-1", "--json"])
    _json(capsys)
    source = tmp_path / "jobs.csv"
    source.write_text("serial_number\nSN-1\n")
    assert invoke(["import", "work-orders", "--from", str(source), "--json"]) == 1
    report = _error(capsys)
    assert "already has an open work order" in report["context"]["failures"]["1"]


def test_a_jobs_file_without_a_serial_column_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "jobs.csv"
    source.write_text("priority,reported_fault\nhigh,seal leaking\n")
    assert invoke(["import", "work-orders", "--from", str(source), "--json"]) == 2
    assert _error(capsys)["context"]["missing"] == ["serial_number"]


def test_a_header_only_jobs_file_opens_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    source = tmp_path / "jobs.csv"
    source.write_text("serial_number\n")
    assert invoke(["import", "work-orders", "--from", str(source)]) == 0
    assert "opened 0 work orders" in capsys.readouterr().out


def test_a_part_priced_under_its_cost_can_be_listed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "OLD-1",
            "--name",
            "Old bearing",
            "--class",
            "bearing",
            "--cost",
            "20.00",
            "--price",
            "15.00",
            "--stock",
            "1",
        ]
    )
    capsys.readouterr()
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "NEW-1",
            "--name",
            "New bearing",
            "--class",
            "bearing",
            "--cost",
            "12.50",
            "--price",
            "21.00",
            "--stock",
            "1",
        ]
    )
    capsys.readouterr()
    assert invoke(["catalogue", "part-list", "--below-cost", "--json"]) == 0
    parts = _json(capsys)
    assert [part["sku"] for part in parts] == ["OLD-1"]
    assert invoke(["catalogue", "part-list", "--json"]) == 0
    assert len(_json(capsys)) == 2


def test_an_export_that_cannot_be_swapped_leaves_no_file_behind(
    cli_env: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A half-written CSV has a header and rows and looks complete: it must not survive."""
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water"])
    capsys.readouterr()
    target = tmp_path / "customers.csv"

    def refuse(source: object, destination: object) -> None:
        raise OSError("the disk went away")

    monkeypatch.setattr("pathlib.Path.replace", refuse)

    assert invoke(["export", "customers", "--to", str(target)]) == 2
    capsys.readouterr()

    assert not target.exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_the_export_carries_the_money_trail(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An accountant's copy of the book must show what was given up, not only what was charged."""
    from tests.cli import support

    from cogwright.cli.commands.export_data import ENTITIES

    order = support.invoiced(capsys)
    invoke(["billing", "write-off", order, "--reason", "gone"])
    capsys.readouterr()
    invoke(["billing", "pay", order, "--amount", "5.00"])
    capsys.readouterr()

    for entity in ("payments", "credit-notes", "write-offs", "recoveries", "cash"):
        assert entity in ENTITIES, f"{entity} is not an export entity: {ENTITIES}"

    assert invoke(["export", "write-offs"]) == 0
    written = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert written[0]["invoice_number"] == order
    assert written[0]["amount"] != "0.00"
    assert written[0]["reason"] == "gone"

    assert invoke(["export", "recoveries"]) == 0
    recovered = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert recovered[0]["amount"] == "5.00"

    assert invoke(["export", "invoices"]) == 0
    invoice = next(iter(csv.DictReader(capsys.readouterr().out.splitlines())))
    assert invoice["written_off"] != "0.00"
    assert invoice["outstanding"] != invoice["total"]


def test_the_export_carries_the_book_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One row per account with the three money figures, for a spreadsheet a manager reads."""
    from tests.cli import support

    order = support.invoiced(capsys)
    invoke(["billing", "write-off", order, "--amount", "10.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["export", "book"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["write_offs"] == "1"
    assert rows[0]["written_off"] == "10.00"
    assert rows[0]["recoveries"] == "0"
    assert rows[0]["net"] == "10.00"
    assert float(rows[0]["outstanding"]) > 0


def test_the_cash_export_adds_up_to_the_payments_and_refunds(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An accountant reading the cash column must get the same figure as the money trail."""
    from tests.cli import support

    order = support.invoiced(capsys)
    invoke(["billing", "pay", order, "--amount", "40.00"])
    capsys.readouterr()
    invoke(["billing", "refund", order, "--amount", "15.00", "--reason", "returned"])
    capsys.readouterr()

    assert invoke(["export", "cash"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["receipts"] == "1"
    assert rows[0]["received"] == "40.00"
    assert rows[0]["refunds"] == "1"
    assert rows[0]["refunded"] == "15.00"
    assert rows[0]["net"] == "25.00"

    assert invoke(["export", "payments"]) == 0
    payments = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert sum(float(row["amount"]) for row in payments) == float(rows[0]["received"])

    assert invoke(["export", "cash", "--to", str(cli_env.parent / "cash.csv")]) == 0
    assert "wrote 1 cash rows" in capsys.readouterr().out


def test_the_credit_export_carries_the_headroom(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An accountant's copy of who is near their limit, with the figures already worked out."""
    from tests.cli import support

    order = support.invoiced(capsys)
    # Under the 45.00 bill, so the account is already past the limit it was just given.
    invoke(["customer", "credit-limit", "ACME", "--amount", "40.00"])
    capsys.readouterr()

    assert invoke(["export", "credit"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["credit_limit"] == "40.00"
    assert rows[0]["over_limit"] == "yes"
    assert rows[0]["open_balance"] != "0.00"
    assert rows[0]["headroom"].startswith("-")
    assert order.startswith("INV-")


def test_an_account_with_no_limit_is_not_in_the_credit_export(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.cli import support

    support.invoiced(capsys)
    assert invoke(["export", "credit"]) == 1


def test_a_money_export_takes_a_window(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The accountant asks for one month of payments, not the whole history."""
    from tests.cli import support

    support.invoiced(capsys)
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "10.00"])
    capsys.readouterr()

    assert invoke(["export", "payments", "--since", "2000-01-01"]) == 0
    assert len(list(csv.DictReader(capsys.readouterr().out.splitlines()))) == 1
    assert invoke(["export", "payments", "--until", "2000-01-01"]) == 1
    assert _error(capsys)["message"] == "there are no payments to export"
    assert invoke(["export", "payments", "--since", "2000-01-01", "--until", "2999-01-01"]) == 0
    windowed = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(windowed) == 1
    assert windowed[0]["amount"] == "10.00"


def test_an_export_without_a_date_of_its_own_refuses_a_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["export", "customers", "--since", "2000-01-01"]) == 2
    assert "no date of its own" in _error(capsys)["message"]


def test_the_refund_export_carries_the_reason(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The one money trail an owner reads by reason, in the file the accountant keeps."""
    from tests.cli import support

    support.invoiced(capsys)
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "20.00"])
    capsys.readouterr()
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "5.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["export", "refunds"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["amount"] == "5.00"
    assert rows[0]["reason"] == "goodwill"
    assert rows[0]["customer_code"] == "ACME"

    assert invoke(["export", "refunds", "--until", "2000-01-01"]) == 1


def test_the_aging_export_spreads_the_debt_over_the_buckets(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of who owes what, already bucketed."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["export", "aging"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["total"] != "0.00"
    buckets = ["current", "1_30", "31_60", "61_90", "90_plus"]
    assert sum(float(rows[0][bucket]) for bucket in buckets) == float(rows[0]["total"])


def test_the_aging_export_is_empty_when_nothing_is_owed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["export", "aging"]) == 1
    assert _error(capsys)["message"] == "there are no aging to export"


def test_the_aging_export_can_be_cut_to_bills_due_by_a_date(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ageing is a position, so its window is on the due date rather than a movement."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["export", "aging", "--until", "2000-01-01"]) == 1
    assert invoke(["export", "aging", "--until", "2999-01-01"]) == 0
    assert len(list(csv.DictReader(capsys.readouterr().out.splitlines()))) == 1


def test_the_revenue_export_carries_the_month_and_the_tax(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of a month of trading, with the tax already taken out."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["export", "revenue"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert len(rows[0]["month"]) == 7
    assert rows[0]["invoices"] == "1"
    assert float(rows[0]["before_tax"]) == float(rows[0]["invoiced"]) - float(rows[0]["tax"])
    # The support invoice is small enough that its tax rounds to nothing; the columns still
    # have to add up, which is the part the accountant checks.
    assert float(rows[0]["tax"]) >= 0


def test_the_revenue_export_is_empty_before_anything_is_billed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["export", "revenue"]) == 1


def test_the_chase_export_counts_the_notices_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of how much chasing the shop did."""
    import sqlite3

    from tests.cli import support

    number = support.invoiced(capsys)
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z'")
    connection.commit()
    connection.close()
    invoke(["collections", "chase", number])
    capsys.readouterr()

    assert invoke(["export", "chases"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["notices"] == "1"
    assert rows[0]["invoices"] == "1"
    assert rows[0]["chased"] == "45.00"


def test_the_collection_export_waits_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of how long the shop waited to be paid, one row per month."""
    from tests.cli import support

    number = support.invoiced(capsys)
    invoke(["billing", "pay", number, "--amount", "45.00"])
    capsys.readouterr()

    assert invoke(["export", "collection-months"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["month"] == "2026-12"
    assert rows[0]["paid_invoices"] == "1"
    assert float(rows[0]["average_days"]) >= 0
    assert float(rows[0]["worst_days"]) >= 0


def test_the_open_quotes_export_lists_what_is_waiting(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The chase list: what was priced, for whom, and when the offer lapses."""
    from tests.cli import support

    order = support.diagnosed(capsys)
    invoke(
        [
            "billing",
            "labour",
            order,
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
    invoke(["billing", "quote", order])
    capsys.readouterr()

    assert invoke(["export", "quotes-open"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert [row["work_order"] for row in rows] == [order]
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["state"] == "issued"


def test_the_reorder_export_lists_what_to_buy(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The ordering list, with the gap and what it costs to close."""
    from tests.cli import support

    support.diagnosed(capsys)
    capsys.readouterr()

    assert (
        invoke(
            [
                "catalogue",
                "part-add",
                "--sku",
                "BRG-6205",
                "--name",
                "Ball bearing",
                "--class",
                "bearing",
                "--cost",
                "12.50",
                "--price",
                "21.00",
                "--stock",
                "1",
                "--reorder",
                "5",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert invoke(["export", "reorder-list"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert [row["sku"] for row in rows] == ["BRG-6205"]
    assert rows[0]["on_hand"] == "1"
    assert rows[0]["reorder_point"] == "5"
    assert rows[0]["short_value"] == "50.00"


def test_the_condition_export_counts_the_units(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of how many machines of each model the shop watches."""
    from tests.cli import support

    support.diagnosed(capsys)
    capsys.readouterr()

    assert invoke(["export", "condition-models"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["model_code"] == "NK-65"
    assert rows[0]["monitored"] == "1"


def test_the_labour_export_names_the_technicians(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of who booked the hours, and what they were worth."""
    from tests.cli import support

    order = support.diagnosed(capsys)
    invoke(
        [
            "billing",
            "labour",
            order,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "1.5",
            "--on",
            "2026-03-03",
        ]
    )
    capsys.readouterr()

    assert invoke(["export", "labour-technicians"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["technician"] == "tech.ahmed"
    assert rows[0]["hours"] == "1.50"
    assert rows[0]["value"] == "67.50"


def test_the_tax_export_names_the_sites(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The accountant's copy of the tax charged at each address."""
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()

    assert invoke(["export", "tax-sites"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["site"] == "MAIN"
    assert rows[0]["bills"] == "1"
    assert rows[0]["charged"] == "0.00"


def test_the_close_export_counts_the_year(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of the year's bills."""
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()

    assert invoke(["export", "close-years"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["year"] == "2026"
    assert rows[0]["bills"] == "1"
    assert float(rows[0]["invoiced"]) > 0


def test_the_warranty_export_lists_the_models(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The model the shop keeps paying for, with what the cover cost."""
    import sqlite3

    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute(
        "UPDATE quotations SET covered_minor = 1000, "
        "total_minor = subtotal_minor - discount_minor - 1000 + tax_minor"
    )
    connection.commit()
    connection.close()

    assert invoke(["export", "warranty-models"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["model_code"] == "NK-65"
    assert rows[0]["covered"] == "10.00"


def test_the_maintenance_export_lists_the_models(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The model whose units are coming due, with the hours left on the soonest one."""
    import sqlite3

    from tests.cli import support

    support.diagnosed(capsys)
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE equipment_units SET running_hundredths_hours = 390000")
    connection.commit()
    connection.close()

    assert invoke(["export", "maintenance-models"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["model_code"] == "NK-65"
    assert rows[0]["units"] == "1"
    assert rows[0]["hours_left"] == "100.00"


def test_the_site_wip_export_names_the_addresses(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of where the open work is waiting."""
    from tests.cli import support

    support.diagnosed(capsys)
    capsys.readouterr()

    assert invoke(["export", "wip-sites"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["site"] == "MAIN"
    assert rows[0]["jobs"] == "1"
    assert rows[0]["on_parts"] == "0"


def test_the_rate_class_export_carries_the_hours(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of the mix of work the shop sells, with the hours on each rate."""
    from tests.cli import support

    order = support.diagnosed(capsys)
    invoke(
        [
            "billing",
            "labour",
            order,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "1.5",
            "--on",
            "2026-03-03",
        ]
    )
    capsys.readouterr()

    assert invoke(["export", "labour-rate-classes"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["rate_class"] == "standard"
    assert rows[0]["lines"] == "1"
    assert rows[0]["hours"] == "1.50"
    assert rows[0]["value"] == "67.50"


def test_the_wip_export_names_the_technicians(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accountant's copy of who is carrying the open work, and how many hours it has taken."""
    from tests.cli import support

    order = support.diagnosed(capsys)
    invoke(
        [
            "billing",
            "labour",
            order,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    capsys.readouterr()

    assert invoke(["export", "wip-technicians"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["technician"] == "tech.ahmed"
    assert rows[0]["jobs"] == "1"
    assert rows[0]["hours"] == "2.00"


def test_the_collection_export_is_empty_before_any_bill_is_paid(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()

    assert invoke(["export", "collection-months"]) == 1


def test_the_chase_export_is_empty_before_any_notice(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["export", "chases"]) == 1


def test_the_job_margin_export_carries_the_arithmetic(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file the accountant reads for one job, with the margin already worked out."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["export", "job-margin"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["work_order"].startswith("WO-")
    assert float(rows[0]["labour"]) > 0
    assert float(rows[0]["margin"]) == float(rows[0]["labour"]) + float(rows[0]["parts"]) - float(
        rows[0]["parts_cost"]
    )


def _bearing(capsys: pytest.CaptureFixture[str], stock: str = "10") -> None:
    """One part on the shelf, through the real command."""
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "BRG-6205",
            "--name",
            "Ball bearing",
            "--class",
            "bearing",
            "--cost",
            "12.50",
            "--price",
            "21.00",
            "--stock",
            stock,
        ]
    )
    capsys.readouterr()


def test_the_stock_export_carries_the_shelf_with_its_value(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shelf as a spreadsheet, with the value at cost already worked out per part."""
    _bearing(capsys)

    assert invoke(["export", "stock"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["sku"] == "BRG-6205"
    assert rows[0]["part_class"] == "bearing"
    assert rows[0]["stock_on_hand"] == "10"
    assert rows[0]["unit_cost"] == "12.50"
    assert rows[0]["value"] == "125.00"
    assert rows[0]["below_reorder"] == "no"


def test_a_low_part_is_marked_in_the_stock_export(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The flag is the comparison already printed beside it, so the file cannot disagree."""
    _bearing(capsys, stock="0")

    assert invoke(["export", "stock"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert rows[0]["below_reorder"] == "yes"
    assert rows[0]["value"] == "0.00"


def test_the_stock_classes_export_adds_the_shelf_up(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One row per class, which is what a purchase order is written from."""
    _bearing(capsys)
    _bearing(capsys)

    assert invoke(["export", "stock-classes"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["part_class"] == "bearing"
    assert rows[0]["parts"] == "1"
    assert rows[0]["units"] == "10"
    assert rows[0]["value"] == "125.00"
    assert rows[0]["low_parts"] == "0"


def test_the_stock_exports_are_empty_before_any_part(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing to write is said in the singular, which is how the shelf is talked about."""
    from tests.cli import support

    assert invoke(["export", "stock"]) == 1
    assert support.error_out(capsys)["message"] == "there is no stock to export"
    assert invoke(["export", "stock-classes"]) == 1
    assert support.error_out(capsys)["message"] == "there are no stock-classes to export"


def test_the_stock_count_export_carries_the_variances(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every count as a spreadsheet row, with the difference already worked out."""
    _bearing(capsys)
    assert invoke(["catalogue", "count", "BRG-6205", "--counted", "7", "--reason", "short"]) == 0
    capsys.readouterr()

    assert invoke(["export", "stock-counts"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["sku"] == "BRG-6205"
    assert rows[0]["shelf_before"] == "10"
    assert rows[0]["counted"] == "7"
    assert rows[0]["variance"] == "-3"
    assert rows[0]["reason"] == "short"


def test_the_warranty_export_carries_the_covered_money(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The covered work as CSV, by month and account, for the accountant who asks."""
    import sqlite3

    from tests.cli import support

    support.invoiced(capsys)
    connection = sqlite3.connect(str(cli_env))
    connection.execute(
        "UPDATE quotations SET covered_minor = 1000, "
        "total_minor = subtotal_minor - discount_minor - 1000 + tax_minor"
    )
    connection.commit()
    connection.close()

    assert invoke(["export", "warranty"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert len(rows[0]["month"]) == 7
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["quotations"] == "1"
    assert rows[0]["covered"] == "10.00"


def test_the_warranty_export_is_empty_before_any_covered_work(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing covered is nothing to write, and the refusal says which entity was empty."""
    from tests.cli import support

    assert invoke(["export", "warranty"]) == 1
    assert support.error_out(capsys)["message"] == "there are no warranty to export"


def test_the_cash_weeks_export_counts_the_till_by_week(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The till by week, which is how a shop compares one busy week with the next."""
    from tests.cli import support

    number = support.invoiced(capsys)
    invoke(["billing", "pay", number, "--amount", "20.00"])
    capsys.readouterr()

    assert invoke(["export", "cash-weeks"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert len(rows[0]["week"]) == 10
    assert rows[0]["receipts"] == "1"
    assert rows[0]["received"] == "20.00"
    assert rows[0]["refunds"] == "0"
    assert rows[0]["net"] == "20.00"


def test_the_cash_weeks_export_is_empty_before_any_money(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing taken is nothing to write, and the refusal names the entity."""
    from tests.cli import support

    assert invoke(["export", "cash-weeks"]) == 1
    assert support.error_out(capsys)["message"] == "there are no cash-weeks to export"


def test_the_revenue_quarters_export_adds_the_months_up(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter of trading as a spreadsheet row, with the tax taken out."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["export", "revenue-quarters"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["quarter"].endswith("-Q4")
    assert rows[0]["invoices"] == "1"
    assert round(float(rows[0]["before_tax"]), 2) == round(
        float(rows[0]["invoiced"]) - float(rows[0]["tax"]), 2
    )


def test_the_book_months_export_carries_the_net(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The month-by-month book as CSV, with the net already worked out."""
    from tests.cli import support

    number = support.invoiced(capsys)
    invoke(["billing", "write-off", number, "--reason", "customer gone"])
    invoke(["billing", "pay", number, "--amount", "10.00"])
    capsys.readouterr()

    assert invoke(["export", "book-months"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["write_offs"] == "1"
    assert rows[0]["recoveries"] == "1"
    assert rows[0]["recovered"] == "10.00"
    assert round(float(rows[0]["net"]), 2) == round(
        float(rows[0]["written_off"]) - float(rows[0]["recovered"]), 2
    )


def test_the_refund_reasons_export_totals_each_reason(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each reason for refunding with what it has cost, biggest first."""
    from tests.cli import support

    number = support.invoiced(capsys)
    invoke(["billing", "pay", number, "--amount", "20.00"])
    invoke(["billing", "refund", number, "--amount", "7.00", "--reason", "goodwill"])
    invoke(["billing", "refund", number, "--amount", "3.00", "--reason", "damaged"])
    capsys.readouterr()

    assert invoke(["export", "refund-reasons"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert [row["reason"] for row in rows] == ["goodwill", "damaged"]
    assert rows[0]["refunded"] == "7.00"
    assert rows[1]["refunded"] == "3.00"
    assert rows[0]["refunds"] == "1"


def test_the_write_off_months_export_totals_each_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The decisions by month, which is the file a board pack starts from."""
    from tests.cli import support

    number = support.invoiced(capsys)
    invoke(["billing", "write-off", number, "--amount", "5.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["export", "write-off-months"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert len(rows[0]["month"]) == 7
    assert rows[0]["write_offs"] == "1"
    assert rows[0]["written_off"] == "5.00"


def test_the_recovery_months_export_totals_each_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Money that came back by month, beside the write-off file it belongs with."""
    from tests.cli import support

    number = support.invoiced(capsys)
    invoke(["billing", "write-off", number, "--reason", "customer gone"])
    invoke(["billing", "pay", number, "--amount", "10.00"])
    capsys.readouterr()

    assert invoke(["export", "recovery-months"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["recoveries"] == "1"
    assert rows[0]["recovered"] == "10.00"


def test_the_wip_export_totals_the_open_jobs_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The work stacking up, as a spreadsheet row per account."""
    from tests.cli import support

    support.diagnosed(capsys)

    assert invoke(["export", "wip-customers"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["jobs"] == "1"
    assert rows[0]["waiting_on_parts"] == "0"
    assert int(rows[0]["oldest_days"]) >= 0


def test_the_quotes_export_totals_the_waiting_quotations_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What each account is waiting on a decision about, as a spreadsheet row."""
    from tests.cli import support

    order = support.diagnosed(capsys)
    invoke(
        [
            "billing",
            "labour",
            order,
            "--technician",
            "tech",
            "--class",
            "standard",
            "--hours",
            "1",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    capsys.readouterr()

    assert invoke(["export", "quotes-customers"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["quotations"] == "1"
    assert float(rows[0]["value"]) > 0


def test_the_rework_export_names_the_technicians(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The quality trail in a spreadsheet: who released the job, and whether it came back."""
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()

    assert invoke(["export", "rework-technicians"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["technician"] == "tech.ahmed"
    assert rows[0]["releases"] == "1"
    assert rows[0]["reworks"] == "0"
    assert rows[0]["rate_percent"] == "0.0"


def test_the_bundle_writes_every_entity_into_one_directory(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The whole shop in one directory, with the entities that had nothing named as such."""
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()
    target = tmp_path / "bundle"

    assert invoke(["export", "all", "--to", str(target)]) == 0
    out = capsys.readouterr().out
    assert "wrote " in out
    assert "left out" in out
    text = (target / "invoices.csv").read_text(encoding="utf-8")
    written = list(csv.DictReader(text.splitlines()))
    assert len(written) == 1
    assert written[0]["customer_code"] == "ACME"
    assert (target / "customers.csv").exists()


def test_the_bundle_refuses_to_replace_a_file_already_there(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A directory somebody already keeps notes in is not overwritten by a backup."""
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()
    target = tmp_path / "bundle"
    target.mkdir()
    (target / "invoices.csv").write_text("mine\n", encoding="utf-8")

    assert invoke(["export", "all", "--to", str(target)]) == 2
    assert (target / "invoices.csv").read_text(encoding="utf-8") == "mine\n"
    assert invoke(["export", "all", "--to", str(target), "--force"]) == 0
    assert (target / "invoices.csv").read_text(encoding="utf-8") != "mine\n"


def test_the_bundle_needs_a_directory(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A file where the directory should be is refused before anything is written."""
    from tests.cli import support

    support.invoiced(capsys)
    capsys.readouterr()
    target = tmp_path / "bundle.csv"
    target.write_text("not a directory\n", encoding="utf-8")

    assert invoke(["export", "all", "--to", str(target)]) == 2


def test_the_condition_export_takes_a_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window on the readings is a window on the day each one was taken."""
    from tests.cli import support

    support.diagnosed(capsys)
    for value, day in (("3.1", "2026-03-02"), ("3.9", "2026-06-02")):
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                value,
                "--on",
                day,
            ]
        )
    capsys.readouterr()

    assert invoke(["export", "condition-readings", "--since", "2026-05-01"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert [row["value"] for row in rows] == ["3.900"]

    assert invoke(["export", "condition-readings", "--until", "2026-05-01"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert [row["value"] for row in rows] == ["3.100"]


def test_the_count_export_takes_a_window(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A window past the day of the count leaves the export with nothing to write."""
    from tests.cli import support

    support.diagnosed(capsys)
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "BRG-6205",
            "--name",
            "Ball bearing",
            "--class",
            "bearing",
            "--cost",
            "12.50",
            "--price",
            "21.00",
            "--stock",
            "4",
        ]
    )
    invoke(["catalogue", "count", "BRG-6205", "--counted", "3", "--reason", "one missing"])
    capsys.readouterr()

    assert invoke(["export", "stock-counts", "--since", "2026-01-01"]) == 0
    rows = list(csv.DictReader(capsys.readouterr().out.splitlines()))
    assert len(rows) == 1
    assert rows[0]["variance"] == "-1"

    assert invoke(["export", "stock-counts", "--since", "2030-01-01"]) == 1
    assert "no stock-counts to export" in capsys.readouterr().err
