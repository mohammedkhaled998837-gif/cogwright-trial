"""The money flow through the command line, including the refusals."""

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


def _workshop(capsys: pytest.CaptureFixture[str]) -> dict[str, str]:
    """A customer, a site, a model, a unit and a job at diagnosis."""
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
            "--commissioned",
            "2023-01-01",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "open", "--unit", "SN-1", "--fault", "noisy", "--json"])
    order = _json(capsys)
    invoke(
        [
            "work-order",
            "finding",
            order["number"],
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
    invoke(["work-order", "diagnose", order["number"], "--json"])
    _json(capsys)
    return {"number": order["number"], "site": site["id"]}


def test_catalogue_commands(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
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
                "10",
                "--json",
            ]
        )
        == 0
    )
    part = _json(capsys)
    assert part["sku"] == "BRG-6205"
    assert part["stock_on_hand"] == 10

    assert (
        invoke(
            [
                "catalogue",
                "part-add",
                "--sku",
                "SEAL-01",
                "--name",
                "Seal",
                "--class",
                "seal",
                "--cost",
                "3.00",
                "--price",
                "7.50",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert invoke(["catalogue", "part-list"]) == 0
    assert "BRG-6205" in capsys.readouterr().out
    assert invoke(["catalogue", "part-list", "--class", "seal", "--json"]) == 0
    assert [row["sku"] for row in _json(capsys)] == ["SEAL-01"]

    assert invoke(["catalogue", "part-show", "BRG-6205", "--json"]) == 0
    assert _json(capsys)["unit_price"]["rendered"] == "21.00"

    assert invoke(["catalogue", "part-update", "BRG-6205", "--price", "24.00", "--json"]) == 0
    assert _json(capsys)["unit_price"]["rendered"] == "24.00"

    assert (
        invoke(["catalogue", "stock", "BRG-6205", "--delta", "-4", "--reason", "issued", "--json"])
        == 0
    )
    assert _json(capsys)["stock_on_hand"] == 6

    assert invoke(["catalogue", "supersede", "SEAL-01", "--by", "BRG-6205", "--json"]) == 0
    assert _json(capsys)["is_active"] is False

    assert (
        invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00", "--json"]) == 0
    )
    assert _json(capsys)["hourly_rate"]["rendered"] == "45.00"
    assert invoke(["catalogue", "rate-list"]) == 0
    assert "standard" in capsys.readouterr().out


def test_catalogue_refusals(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert invoke(["catalogue", "part-list"]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["catalogue", "rate-list"]) == 1
    assert _error(capsys)["error"] == "no_result"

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
        ]
    )
    capsys.readouterr()
    assert (
        invoke(
            [
                "catalogue",
                "part-add",
                "--sku",
                "BRG-6205",
                "--name",
                "Duplicate",
                "--class",
                "bearing",
                "--cost",
                "1",
                "--price",
                "2",
            ]
        )
        == 2
    )
    assert _error(capsys)["error"] == "conflict"

    assert invoke(["catalogue", "stock", "BRG-6205", "--delta", "-5", "--reason", "issued"]) == 2
    assert _error(capsys)["error"] == "validation_error"


def test_the_money_flow(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "10",
        ]
    )
    capsys.readouterr()

    assert (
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
                "--json",
            ]
        )
        == 0
    )
    assert _json(capsys)["amount"]["rendered"] == "67.50"

    assert invoke(["billing", "part", order, "--sku", "BRG-6205", "--quantity", "2", "--json"]) == 0
    assert _json(capsys)["amount"]["rendered"] == "42.00"

    assert invoke(["billing", "lines", order, "--json"]) == 0
    lines = _json(capsys)
    assert len(lines["labour"]) == 1
    assert len(lines["parts"]) == 1
    assert invoke(["billing", "lines", order]) == 0
    assert "tech.ahmed" in capsys.readouterr().out

    assert invoke(["billing", "quote", order, "--json"]) == 0
    quotation = _json(capsys)
    assert quotation["subtotal"]["rendered"] == "109.50"
    assert quotation["tax"]["rendered"] == "15.88"
    assert quotation["total"]["rendered"] == "125.38"

    assert invoke(["billing", "quotations", order, "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["billing", "quotations", order]) == 0
    assert "issued" in capsys.readouterr().out

    assert invoke(["billing", "accept", order, "--json"]) == 0
    assert _json(capsys)["state"] == "accepted"

    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    capsys.readouterr()

    assert invoke(["billing", "invoice", order, "--json"]) == 0
    invoice = _json(capsys)
    assert invoice["number"] == "INV-2026-00001"
    assert invoice["total"]["rendered"] == "125.38"
    assert invoice["due_at"].endswith("Z")

    assert invoke(["billing", "invoices"]) == 0
    assert "INV-2026-00001" in capsys.readouterr().out

    assert invoke(["billing", "pay", "INV-2026-00001", "--amount", "25.38", "--json"]) == 0
    paid = _json(capsys)
    assert paid["state"] == "part_paid"
    assert paid["outstanding"]["rendered"] == "100.00"

    assert invoke(["billing", "pay", "INV-2026-00001", "--amount", "100.00", "--json"]) == 0
    assert _json(capsys)["state"] == "paid"

    assert invoke(["billing", "invoices", "--state", "paid", "--json"]) == 0
    assert len(_json(capsys)) == 1


def test_declining_and_voiding(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
    assert invoke(["billing", "decline", order, "--json"]) == 0
    assert _json(capsys)["state"] == "declined"
    assert invoke(["work-order", "show", order, "--json"]) == 0
    assert _json(capsys)["state"] == "cancelled"


def test_billing_refusals(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    order = _workshop(capsys)["number"]
    capsys.readouterr()

    assert invoke(["billing", "lines", order]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["billing", "quotations", order]) == 1
    assert _error(capsys)["error"] == "no_result"

    assert invoke(["billing", "quote", order]) == 1
    assert _error(capsys)["error"] == "rule_violation"

    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
        ]
    )
    capsys.readouterr()
    assert invoke(["billing", "part", order, "--sku", "BRG-6205", "--quantity", "5"]) == 1
    assert _error(capsys)["error"] == "rule_violation"

    assert invoke(["billing", "invoice", order]) == 1
    assert _error(capsys)["error"] == "rule_violation"
    assert invoke(["billing", "invoices"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_catalogue_and_billing_text_outputs(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _workshop(capsys)["number"]
    assert invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"]) == 0
    assert "standard" in capsys.readouterr().out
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
            "10",
        ]
    )
    capsys.readouterr()
    assert invoke(["billing", "part", order, "--sku", "BRG-6205", "--quantity", "2"]) == 0
    assert "BRG-6205" in capsys.readouterr().out
    assert invoke(["catalogue", "part-show", "BRG-6205"]) == 0
    assert "Ball bearing" in capsys.readouterr().out


def test_voiding_an_unpaid_invoice_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    assert invoke(["billing", "void", "INV-2026-00001", "--json"]) == 0
    assert _json(capsys)["state"] == "void"
    assert invoke(["billing", "void", "INV-2026-00001"]) == 1
    assert _error(capsys)["error"] == "rule_violation"


def test_the_quotation_report_shows_what_is_waiting(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["report", "quotes"]) == 1
    assert _error(capsys)["error"] == "no_result"
    workshop = _workshop(capsys)
    number = workshop["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
    capsys.readouterr()
    invoke(
        [
            "billing",
            "labour",
            number,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "1.0",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["billing", "quote", number, "--json"])
    _json(capsys)
    assert invoke(["report", "quotes", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["work_order"] == number
    assert rows[0]["state"] == "issued"
    assert invoke(["report", "quotes"]) == 0
    assert number in capsys.readouterr().out


def test_the_job_margin_report_prices_what_was_booked(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["report", "jobs"]) == 1
    assert _error(capsys)["error"] == "no_result"
    workshop = _workshop(capsys)
    number = workshop["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
    capsys.readouterr()
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "BRG-6205",
            "--name",
            "Bearing",
            "--class",
            "bearing",
            "--cost",
            "12.50",
            "--price",
            "21.00",
            "--stock",
            "10",
        ]
    )
    capsys.readouterr()
    invoke(
        [
            "billing",
            "labour",
            number,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "2.0",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["billing", "part", number, "--sku", "BRG-6205", "--quantity", "2", "--json"])
    _json(capsys)
    assert invoke(["report", "jobs", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["work_order"] == number
    assert rows[0]["labour"] == "90.00"
    assert rows[0]["parts"] == "42.00"
    assert rows[0]["parts_cost"] == "25.00"
    assert rows[0]["margin"] == "107.00"
    assert invoke(["report", "jobs"]) == 0
    assert number in capsys.readouterr().out


def test_the_aging_report_buckets_what_is_owed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["report", "aging"]) == 1
    assert _error(capsys)["error"] == "no_result"
    workshop = _workshop(capsys)
    number = workshop["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
    capsys.readouterr()
    invoke(
        [
            "billing",
            "labour",
            number,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "1.0",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["billing", "quote", number, "--json"])
    _json(capsys)
    invoke(["billing", "accept", number, "--json"])
    _json(capsys)
    invoke(["work-order", "move", number, "--to", "in_progress"])
    invoke(["work-order", "move", number, "--to", "inspection"])
    invoke(["work-order", "move", number, "--to", "released"])
    capsys.readouterr()
    invoke(["billing", "invoice", number, "--json"])
    _json(capsys)
    assert invoke(["report", "aging", "--json"]) == 0
    buckets = _json(capsys)
    assert buckets[0]["invoices"] == 1
    assert invoke(["report", "aging"]) == 0
    assert "current" in capsys.readouterr().out


def test_unfitting_a_part_puts_it_back_on_the_shelf(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "10",
        ]
    )
    capsys.readouterr()
    assert invoke(["billing", "part", order, "--sku", "BRG-6205", "--quantity", "2", "--json"]) == 0
    line = _json(capsys)["id"]

    assert invoke(["billing", "unfit", order, line, "--reason", "wrong size", "--json"]) == 0
    assert _json(capsys) == {}
    assert invoke(["catalogue", "part-show", "BRG-6205", "--json"]) == 0
    assert _json(capsys)["stock_on_hand"] == 10

    assert invoke(["billing", "part", order, "--sku", "BRG-6205", "--quantity", "3", "--json"]) == 0
    kept = _json(capsys)["id"]
    assert (
        invoke(["billing", "unfit", order, kept, "--quantity", "1", "--reason", "one wrong"]) == 0
    )
    assert "QUANTITY LEFT" in capsys.readouterr().out

    assert invoke(["billing", "unfit", order, kept, "--reason", ""]) == 2
    assert _error(capsys)["error"] == "validation_error"


def test_unbooking_hours_takes_them_off_the_job(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
    capsys.readouterr()
    assert (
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
                "--json",
            ]
        )
        == 0
    )
    line = _json(capsys)["id"]

    assert invoke(["billing", "unbook", order, line, "--reason", "wrong job", "--json"]) == 0
    unbooked = _json(capsys)
    assert unbooked["hours"] == {"hundredths": 150, "rendered": "1.50"}
    assert invoke(["billing", "lines", order, "--json"]) == 0
    assert _json(capsys)["labour"] == []

    assert invoke(["billing", "unbook", order, line, "--reason", "wrong job"]) == 2
    assert _error(capsys)["error"] == "not_found"


def test_a_stock_count_corrects_the_shelf(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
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
            "10",
            "--json",
        ]
    )
    _json(capsys)
    assert (
        invoke(
            ["catalogue", "count", "BRG-6205", "--counted", "7", "--reason", "quarterly", "--json"]
        )
        == 0
    )
    assert _json(capsys)["stock_on_hand"] == 7
    assert (
        invoke(["catalogue", "count", "BRG-6205", "--counted", "9", "--reason", "found two"]) == 0
    )
    assert "VARIANCE" in capsys.readouterr().out
    assert invoke(["catalogue", "count", "BRG-6205", "--counted", "9"]) == 2
    assert _error(capsys)["error"] == "usage_error"


def test_the_stock_count_report_names_the_difference(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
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
            "10",
        ]
    )
    capsys.readouterr()
    assert invoke(["report", "stock-counts"]) == 1
    assert _error(capsys)["error"] == "no_result"

    invoke(["catalogue", "count", "BRG-6205", "--counted", "7", "--reason", "two missing"])
    capsys.readouterr()
    assert invoke(["report", "stock-counts", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["sku"] == "BRG-6205"
    assert rows[0]["variance"] == -3
    assert invoke(["report", "stock-counts"]) == 0
    assert "-3" in capsys.readouterr().out


def test_writing_off_a_balance_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command an operator runs when the money is not coming, through the real parser."""
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    assert (
        invoke(
            [
                "billing",
                "write-off",
                "INV-2026-00001",
                "--reason",
                "customer gone",
                "--json",
            ]
        )
        == 0
    )
    invoice = _json(capsys)
    assert invoice["written_off"]["minor"] == invoice["total"]["minor"]
    assert invoice["outstanding"]["minor"] == 0
    # The ageing board shows the money given up on rather than an empty answer: the bill is
    # not owed any more, but what happened to it is still a figure a manager reads.
    status = invoke(["report", "aging"])
    printed = capsys.readouterr().out
    assert status == 0
    assert "WRITTEN OFF" in printed
    assert invoke(["report", "overdue"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_a_partial_write_off_from_the_command_line_needs_an_amount(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    assert (
        invoke(
            [
                "billing",
                "write-off",
                "INV-2026-00001",
                "--amount",
                "10.00",
                "--reason",
                "goodwill",
                "--json",
            ]
        )
        == 0
    )
    invoice = _json(capsys)
    assert invoice["written_off"]["rendered"] == "10.00"
    assert invoice["outstanding"]["minor"] > 0


def test_the_invoice_text_names_every_reason_the_balance_is_not_the_total(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A credited or written-off bill must say so, or the operator sees a total and a gap."""
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "gone", "--amount", "10.00"])
    capsys.readouterr()
    assert invoke(["billing", "invoices"]) == 0
    capsys.readouterr()
    assert invoke(["billing", "pay", "INV-2026-00001", "--amount", "5.00"]) == 0
    printed = capsys.readouterr().out
    assert "credited" in printed
    assert "written off" in printed
    assert "10.00" in printed


def test_the_write_off_dry_run_records_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The preview prints the balance it would leave, and the invoice is untouched."""
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert (
        invoke(
            [
                "billing",
                "write-off",
                "INV-2026-00001",
                "--amount",
                "10.00",
                "--reason",
                "preview",
                "--dry-run",
                "--json",
            ]
        )
        == 0
    )
    preview = _json(capsys)
    assert preview["giving_up"] == "10.00"
    assert preview["written_off_before"] == "0.00"
    assert preview["outstanding_after"] != preview["outstanding_before"]

    assert invoke(["billing", "write-off", "INV-2026-00001", "--reason", "gone", "--json"]) == 0
    assert _json(capsys)["written_off"]["minor"] > 0


def test_the_credit_dry_run_records_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The credit preview prints the tax share and the balance, and issues nothing."""
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert (
        invoke(
            [
                "billing",
                "credit",
                "INV-2026-00001",
                "--amount",
                "10.00",
                "--reason",
                "preview",
                "--dry-run",
                "--json",
            ]
        )
        == 0
    )
    preview = _json(capsys)
    assert preview["crediting"] == "10.00"
    assert preview["credited_before"] == "0.00"
    assert preview["tax_share"] != "0.00"

    credit = ["billing", "credit", "INV-2026-00001", "--amount", "10.00", "--reason", "ok"]
    assert invoke(credit) == 0
    capsys.readouterr()
    assert invoke(["billing", "invoices", "--json"]) == 0
    assert _json(capsys)[0]["credited"]["rendered"] == "10.00"


def test_the_refund_dry_run_records_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The refund preview prints what would go back, and the invoice is untouched."""
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    capsys.readouterr()

    preview_call = [
        "billing",
        "refund",
        "INV-2026-00001",
        "--amount",
        "10.00",
        "--reason",
        "preview",
        "--dry-run",
        "--json",
    ]
    assert invoke(preview_call) == 0
    preview = _json(capsys)
    assert preview["refunding"] == "10.00"
    assert preview["paid_before"] == "40.00"
    assert preview["paid_after"] == "30.00"

    assert invoke(["billing", "invoices", "--json"]) == 0
    assert _json(capsys)[0]["paid"]["rendered"] == "40.00"


def test_the_payment_dry_run_records_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The payment preview prints the balance it would leave, and books nothing."""
    order = _workshop(capsys)["number"]
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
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
            "2",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    preview_call = [
        "billing",
        "pay",
        "INV-2026-00001",
        "--amount",
        "25.00",
        "--dry-run",
        "--json",
    ]
    assert invoke(preview_call) == 0
    preview = _json(capsys)
    assert preview["paying"] == "25.00"
    assert preview["recovered"] == "0.00"
    assert preview["outstanding_after"] != preview["outstanding_before"]

    assert invoke(["billing", "invoices", "--json"]) == 0
    assert _json(capsys)[0]["paid"]["rendered"] == "0.00"


def test_the_invoice_list_takes_a_window_of_issue_dates(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An accountant asking for March gets March, not the newest hundred rows."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["billing", "invoices", "--since", "2000-01-01", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["billing", "invoices", "--until", "2000-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "no invoices match"
    assert (
        invoke(["billing", "invoices", "--since", "2000-01-01", "--until", "2999-01-01", "--json"])
        == 0
    )
    assert len(_json(capsys)) == 1


def test_an_invoice_dry_run_shows_the_money_and_records_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A clerk checking a bill before it goes out, through the parser."""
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

    assert invoke(["billing", "invoice", order, "--dry-run", "--json"]) == 0
    preview = _json(capsys)
    assert preview["work_order"].startswith("wo_")
    assert preview["total"] != "0.00"
    assert preview["due_on"]
    assert preview["credit_limit"] is None
    assert preview["headroom_after"] is None

    # Nothing was written: the listing has no invoices at all.
    assert invoke(["billing", "invoices", "--json"]) == 1

    assert invoke(["billing", "invoice", order, "--dry-run"]) == 0
    assert "nothing recorded" in capsys.readouterr().out


def test_the_invoice_list_can_be_narrowed_to_one_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A customer ringing about their account gets their bills, not the whole book."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["billing", "invoices", "--customer", "ACME", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["billing", "invoices", "--customer", "NOBODY", "--json"]) == 1
    assert _error(capsys)["message"] == "no invoices match"


def test_the_invoice_list_can_show_only_what_is_still_owed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The chase list is the bills with money on them, not every bill ever issued."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["billing", "invoices", "--unpaid", "--json"]) == 0
    assert len(_json(capsys)) == 1

    invoke(["billing", "invoices", "--json"])
    total = _json(capsys)[0]["total"]["rendered"]
    invoke(["billing", "pay", "INV-2026-00001", "--amount", total])
    capsys.readouterr()
    assert invoke(["billing", "invoices", "--unpaid", "--json"]) == 1
    assert _error(capsys)["message"] == "no invoices match"
    assert invoke(["billing", "invoices", "--json"]) == 0


def test_the_stock_count_report_can_show_only_the_differences(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A count that found the shelf right is not news; the ones that found a gap are."""
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "SEAL-9",
            "--name",
            "Shaft seal",
            "--class",
            "seal",
            "--cost",
            "2.00",
            "--price",
            "4.00",
            "--stock",
            "5",
        ]
    )
    capsys.readouterr()
    invoke(["catalogue", "count", "SEAL-9", "--counted", "5", "--reason", "spot check"])
    capsys.readouterr()

    assert invoke(["report", "stock-counts", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "stock-counts", "--variances-only", "--json"]) == 1
    assert _error(capsys)["message"] == "no count found a difference"


def test_a_void_dry_run_shows_what_it_would_clear(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Voiding is the one adjustment that removes the charge, so it gets a preview too."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["billing", "void", "INV-2026-00001", "--dry-run", "--json"]) == 0
    preview = _json(capsys)
    assert preview["number"] == "INV-2026-00001"
    assert preview["state"] == "issued"
    assert preview["clears"] != "0.00"

    # Nothing was written: the bill is still issued.
    assert invoke(["billing", "invoices", "--state", "void", "--json"]) == 1

    assert invoke(["billing", "void", "INV-2026-00001", "--dry-run"]) == 0
    assert "nothing recorded" in capsys.readouterr().out


def test_a_void_dry_run_refuses_a_bill_with_money_on_it(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The preview runs the same refusals the write runs."""
    from tests.cli import support

    support.invoiced(capsys)
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "5.00"])
    capsys.readouterr()

    assert invoke(["billing", "void", "INV-2026-00001", "--dry-run", "--json"]) == 1
    assert "credit it instead" in _error(capsys)["message"]


def test_the_invoice_list_can_show_only_what_is_overdue(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A bill due today is not late; the list starts the day after the due date."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["billing", "invoices", "--overdue", "--json"]) == 1
    assert _error(capsys)["message"] == "no invoices match"

    # Backdate the due date so the bill is genuinely late, then ask again.
    import sqlite3

    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z'")
    connection.commit()
    connection.close()

    assert invoke(["billing", "invoices", "--overdue", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["billing", "invoices", "--overdue"]) == 0
    assert "INV-2026-00001" in capsys.readouterr().out


def test_the_invoice_list_can_be_sorted_and_floored(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop reading the biggest bills, or the ones closest to their due date."""
    from tests.cli import support

    support.invoiced(capsys)

    assert invoke(["billing", "invoices", "--sort", "total", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["number"] == "INV-2026-00001"

    assert invoke(["billing", "invoices", "--sort", "due", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["billing", "invoices", "--sort", "outstanding", "--json"]) == 0
    assert len(_json(capsys)) == 1

    # The floor is on the bill's total, so a bill below it drops out of the list.
    assert invoke(["billing", "invoices", "--min-amount", "9999.00", "--json"]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["billing", "invoices", "--min-amount", "1.00", "--json"]) == 0
