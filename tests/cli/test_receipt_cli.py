"""One payment against several invoices, from the command line."""

from __future__ import annotations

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
    monkeypatch.setenv("COGWRIGHT_TAX_RATE_BP", "1450")
    return database


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def _account(capsys: pytest.CaptureFixture[str]) -> str:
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
    site = str(_json(capsys)["id"])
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
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00", "--json"])
    _json(capsys)
    return site


def _bill(capsys: pytest.CaptureFixture[str], site: str, serial: str) -> str:
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site,
            "--serial",
            serial,
            "--commissioned",
            "2023-01-01",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "open", "--unit", serial, "--fault", "noisy", "--json"])
    order = str(_json(capsys)["number"])
    invoke(
        [
            "work-order",
            "finding",
            order,
            "--code",
            "bearing_wear",
            "--severity",
            "major",
            "--description",
            "rough bearing",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "diagnose", order, "--json"])
    _json(capsys)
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
            "--json",
        ]
    )
    _json(capsys)
    invoke(["billing", "quote", order, "--json"])
    _json(capsys)
    invoke(["billing", "accept", order, "--json"])
    _json(capsys)
    for state in ("in_progress", "inspection", "released"):
        invoke(["work-order", "move", order, "--to", state, "--json"])
        _json(capsys)
    invoke(["billing", "invoice", order, "--json"])
    return str(_json(capsys)["number"])


def test_a_receipt_settles_the_oldest_invoice_first(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = _account(capsys)
    first = _bill(capsys, site, "SN-1")
    second = _bill(capsys, site, "SN-2")

    assert invoke(["billing", "receipt", "ACME", "--amount", "70.00", "--json"]) == 0
    receipt = _json(capsys)
    assert receipt["customer_code"] == "ACME"
    assert receipt["amount"]["rendered"] == "70.00"
    assert receipt["allocated"]["rendered"] == "70.00"
    assert [row["invoice_number"] for row in receipt["allocations"]] == [first, second]
    assert receipt["allocations"][1]["outstanding_after"]["rendered"] == "33.06"

    assert invoke(["billing", "invoices", "--state", "paid", "--json"]) == 0
    assert [row["number"] for row in _json(capsys)] == [first]

    assert invoke(["billing", "receipt", "ACME", "--amount", "10.00"]) == 0
    text = capsys.readouterr().out
    assert second in text
    assert "10.00" in text


def test_a_receipt_larger_than_the_debt_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = _account(capsys)
    _bill(capsys, site, "SN-1")
    assert invoke(["billing", "receipt", "ACME", "--amount", "90.00"]) == 1
    error = _error(capsys)
    assert "larger than the account owes" in error["message"]
    assert error["context"]["owed"] == "51.53"


def test_a_receipt_with_nothing_owed_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _account(capsys)
    assert invoke(["billing", "receipt", "ACME", "--amount", "10.00"]) == 1
    assert _error(capsys)["error"] == "rule_violation"


def test_a_receipt_of_zero_is_refused(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    site = _account(capsys)
    _bill(capsys, site, "SN-1")
    assert invoke(["billing", "receipt", "ACME", "--amount", "0.00"]) == 2
    assert _error(capsys)["error"] == "money_invalid"


def test_a_receipt_for_an_unknown_account_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _account(capsys)
    assert invoke(["billing", "receipt", "NOBODY", "--amount", "10.00"]) == 2
    assert _error(capsys)["error"] == "not_found"


def test_a_dry_run_shows_the_split_and_records_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = _account(capsys)
    first = _bill(capsys, site, "SN-1")
    second = _bill(capsys, site, "SN-2")

    assert invoke(["billing", "receipt", "ACME", "--amount", "70.00", "--dry-run", "--json"]) == 0
    preview = _json(capsys)
    assert preview["customer_code"] == "ACME"
    assert preview["owed_before"]["rendered"] == "103.06"
    assert preview["owed_after"]["rendered"] == "33.06"
    assert [row["invoice_number"] for row in preview["allocations"]] == [first, second]

    assert invoke(["billing", "invoices", "--state", "paid", "--json"]) != 0
    assert _error(capsys)["context"] == {"state": "paid"}

    assert invoke(["billing", "receipt", "ACME", "--amount", "70.00", "--dry-run"]) == 0
    text = capsys.readouterr().out
    assert first in text and second in text
    assert "nothing recorded" in text


def test_a_dry_run_of_more_than_is_owed_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = _account(capsys)
    _bill(capsys, site, "SN-1")
    assert invoke(["billing", "receipt", "ACME", "--amount", "9999.00", "--dry-run", "--json"]) != 0
    assert "larger" in _error(capsys)["message"]
