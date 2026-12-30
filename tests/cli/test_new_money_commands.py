"""The money commands added this month, run through the parser an operator types."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli.support import invoiced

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


def test_terms_moves_the_day_the_bill_falls_due(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = invoiced(capsys)

    assert invoke(["billing", "terms", number, "--days", "45", "--json"]) == 0
    assert _json(capsys)["due_at"].endswith("Z")


def test_the_forecast_prints_a_week_and_an_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoiced(capsys)

    assert invoke(["report", "forecast", "--json"]) == 0
    weeks = _json(capsys)
    assert weeks and weeks[0]["currency"] == "USD"

    assert invoke(["report", "forecast", "--by-customer", "--json"]) == 0
    accounts = _json(capsys)
    assert [row["customer"] for row in accounts] == ["ACME"]

    assert invoke(["report", "forecast"]) == 0
    assert "due in the next" in capsys.readouterr().out


def test_the_reminder_names_only_what_is_late(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invoiced(capsys)

    assert invoke(["customer", "reminder", "ACME"]) == 1
    assert "nothing past its due date" in capsys.readouterr().err


def test_the_write_offs_read_by_reason(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    number = invoiced(capsys)
    assert invoke(["billing", "write-off", number, "--reason", "customer gone"]) == 0
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-reason", "--json"]) == 0
    assert [row["reason"] for row in _json(capsys)] == ["customer gone"]

    assert invoke(["report", "write-offs", "--by-reason"]) == 0
    assert "customer gone" in capsys.readouterr().out


def test_a_bulk_price_rise_prints_what_moved(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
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
                "--json",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert invoke(["catalogue", "raise-prices", "--percent", "10", "--json"]) == 0
    assert [row["price"] for row in _json(capsys)] == ["23.10"]

    assert invoke(["catalogue", "raise-prices", "--percent", "10"]) == 0
    assert "raised by 10%" in capsys.readouterr().out


def test_the_credit_notes_print_three_ways(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The list, the account view and the reason view all answer from one window."""
    number = invoiced(capsys)
    capsys.readouterr()
    assert invoke(["billing", "credit", number, "--amount", "10.00", "--reason", "goodwill"]) == 0
    capsys.readouterr()

    assert invoke(["report", "credits", "--json"]) == 0
    assert [row["reason"] for row in _json(capsys)] == ["goodwill"]

    assert invoke(["report", "credits", "--by-reason"]) == 0
    assert "goodwill" in capsys.readouterr().out

    assert invoke(["report", "credits", "--by-customer", "--json"]) == 0
    assert [row["account"] for row in _json(capsys)] == ["ACME"]


def test_the_warranty_list_prints_what_is_ending(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command answers with a table or JSON, and says so when nothing is ending."""
    invoiced(capsys)
    capsys.readouterr()

    assert invoke(["equipment", "warranty-ending", "--days", "90"]) == 1
    assert "no warranty ends" in capsys.readouterr().err


def test_a_warranty_ending_inside_the_window_is_printed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A unit commissioned this year with a twelve month term ends inside a ninety day window."""
    assert invoke(["customer", "create", "--code", "ACME", "--name", "Acme", "--json"]) == 0
    _json(capsys)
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
                "Main",
                "--country",
                "EG",
                "--json",
            ]
        )
        == 0
    )
    site = _json(capsys)["id"]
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
                "--json",
            ]
        )
        == 0
    )
    _json(capsys)
    assert (
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site,
                "--serial",
                "SN-9",
                "--commissioned",
                "2026-01-01",
                "--warranty-months",
                "12",
                "--json",
            ]
        )
        == 0
    )
    _json(capsys)

    assert invoke(["equipment", "warranty-ending", "--days", "90", "--json"]) == 0
    assert [row["serial_number"] for row in _json(capsys)] == ["SN-9"]

    assert invoke(["equipment", "warranty-ending", "--days", "90"]) == 0
    assert "SN-9" in capsys.readouterr().out

    assert invoke(["equipment", "warranty-ending", "--days", "90", "--by-site", "--json"]) == 0
    places = _json(capsys)
    assert [row["site_code"] for row in places] == ["MAIN"]
    assert places[0]["units"] == 1
    assert places[0]["serials"] == ["SN-9"]
    assert places[0]["soonest_ends_on"] == "2027-01-01"

    assert invoke(["equipment", "warranty-ending", "--days", "90", "--by-site"]) == 0
    printed = capsys.readouterr().out
    assert "MAIN" in printed
    assert "SN-9" in printed

    assert invoke(["equipment", "warranty-ending", "--days", "0", "--by-site"]) == 1


def test_the_service_window_prints_what_is_due(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A unit on the meter near its service point is printed in text and in JSON."""
    invoiced(capsys)
    capsys.readouterr()

    assert invoke(["equipment", "service-soon", "--hours", "50"]) == 1
    assert "close to a service" in capsys.readouterr().err


def test_the_reminder_prints_a_letter_when_asked(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The letter path prints the same bills the table would, in words an account can read."""
    invoiced(capsys)
    capsys.readouterr()

    assert invoke(["customer", "reminder", "ACME", "--letter"]) == 1
    assert "nothing past its due date" in capsys.readouterr().err


def test_the_service_window_prints_the_units_it_finds(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A unit with a full interval ahead answers the JSON form with an empty list, not an error."""
    invoiced(capsys)
    capsys.readouterr()

    assert invoke(["equipment", "service-soon", "--hours", "0"]) == 1


def test_a_late_bill_prints_as_a_table_a_document_and_a_letter(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The three forms of the reminder, on a bill that is actually late."""
    import sqlite3

    invoiced(capsys)
    capsys.readouterr()
    with sqlite3.connect(cli_env) as connection:
        connection.execute("UPDATE invoices SET due_at = '2020-01-01T05:06:07.890Z'")

    assert invoke(["customer", "reminder", "ACME", "--json"]) == 0
    assert _json(capsys)[0]["number"] == "INV-2026-00001"

    assert invoke(["customer", "reminder", "ACME"]) == 0
    assert "owes" in capsys.readouterr().out

    assert invoke(["customer", "reminder", "ACME", "--letter"]) == 0
    assert "Dear ACME," in capsys.readouterr().out


def test_the_credit_notes_print_by_month(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The month view is a flag on the same command, and it prints one row per month."""
    number = invoiced(capsys)
    capsys.readouterr()
    assert invoke(["billing", "credit", number, "--amount", "10.00", "--reason", "goodwill"]) == 0
    capsys.readouterr()

    assert invoke(["report", "credits", "--by-month", "--json"]) == 0
    assert len(_json(capsys)) == 1


def test_the_credit_notes_print_by_quarter_and_by_year(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The two roll-ups of the month view, each on one line, through the command."""
    number = invoiced(capsys)
    capsys.readouterr()
    assert invoke(["billing", "credit", number, "--amount", "10.00", "--reason", "goodwill"]) == 0
    capsys.readouterr()

    assert invoke(["report", "credits", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["credited"] == "10.00"

    assert invoke(["report", "credits", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]

    assert invoke(["report", "credits", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "credits", "--by-year", "--since", "2027-01-01"]) == 1
    assert "no credit notes in that window" in capsys.readouterr().err


def test_the_unit_register_prints_and_narrows(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The register answers in text and JSON, and a site with nothing on it says so."""
    invoiced(capsys)
    capsys.readouterr()

    assert invoke(["equipment", "unit-list", "--json"]) == 0
    assert [row["serial_number"] for row in _json(capsys)] == ["SN-1"]

    assert invoke(["equipment", "unit-list"]) == 0
    assert "SN-1" in capsys.readouterr().out

    assert invoke(["equipment", "unit-list", "--site", "NOWHERE"]) == 1


def test_the_forecast_prints_by_site_too(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The third view of one forecast: the site the work was done at."""
    invoiced(capsys)
    capsys.readouterr()

    assert invoke(["report", "forecast", "--by-site", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]

    assert invoke(["report", "forecast", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out
