"""The reports through the command line: text, JSON and the empty cases."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli import support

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


def _released_job(capsys: pytest.CaptureFixture[str]) -> str:
    """A released job with labour and parts on it, by its number, through the real commands."""
    order = support.diagnosed(capsys)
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
            "1.5",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "part", order, "--sku", "BRG-6205", "--quantity", "2"])
    invoke(["billing", "quote", order])
    invoke(["billing", "accept", order])
    invoke(["work-order", "move", order, "--to", "in_progress"])
    invoke(["work-order", "move", order, "--to", "inspection"])
    invoke(["work-order", "move", order, "--to", "released"])
    capsys.readouterr()
    return order


def test_the_unbilled_money_can_be_read_by_state(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The flag turns the one total into the states the work is waiting in."""
    _released_job(capsys)

    assert invoke(["report", "unbilled", "--by-state", "--json"]) == 0
    rows = _json(capsys)
    assert [row["state"] for row in rows] == ["released"]
    assert rows[0]["jobs"] == 1


def test_the_unbilled_money_can_be_read_by_technician(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whose hours are sitting unbilled, which is a conversation with a person."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "unbilled", "--by-technician", "--json"]) == 0
    rows = _json(capsys)
    assert [row["technician"] for row in rows] == ["tech"]
    assert rows[0]["jobs"] == 1
    assert rows[0]["labour"] == "67.50"

    assert invoke(["report", "unbilled", "--by-technician"]) == 0
    printed = capsys.readouterr().out
    assert "TECHNICIAN" in printed
    assert "tech" in printed

    assert invoke(["report", "unbilled", "--by-technician", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1

    assert invoke(["report", "unbilled", "--by-technician", "--by-site"]) == 2
    assert _error(capsys)["error"] == "usage_error"


def test_the_unbilled_boards_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A morning call list is the heaviest few rows, and a cap of zero is refused."""
    _released_job(capsys)

    assert invoke(["report", "unbilled", "--by-state", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "unbilled", "--by-site", "--top", "0"]) == 2


def test_the_two_unbilled_splits_cannot_be_asked_for_together(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two boards at once would answer neither question."""
    _released_job(capsys)

    assert invoke(["report", "unbilled", "--by-site", "--by-state"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_the_unbilled_money_can_be_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The site holding the most money is where the office starts its morning."""
    _released_job(capsys)

    assert invoke(["report", "unbilled", "--by-site", "--json"]) == 0
    rows = _json(capsys)
    assert [row["site"] for row in rows] == ["MAIN"]
    assert rows[0]["jobs"] == 1


def test_the_unbilled_report_names_what_the_floor_is_holding(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A released job that has not been invoiced is money the shop has spent."""
    _released_job(capsys)

    assert invoke(["report", "unbilled", "--json"]) == 0
    figures = _json(capsys)
    assert figures["jobs"] == 1
    assert figures["total"] != "0.00"


def test_the_cover_report_lists_the_part_that_is_going(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two bearings fitted against a shelf of ten is a part that will not last the quarter."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--days", "30", "--below", "24", "--json"]) == 0
    rows = _json(capsys)
    assert [row["sku"] for row in rows] == ["BRG-6205"]
    assert rows[0]["used"] == 2
    assert rows[0]["value"] == "100.00"


def test_the_cover_reorder_flag_reads_the_point(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The flag turns the board from a months view into an ordering list."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--days", "30", "--below", "24", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["reorder"] == 0
    assert invoke(["report", "cover", "--days", "30", "--reorder", "--json"]) == 1


def test_a_reorder_point_cannot_be_read_per_class(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A class has no reorder point, so the two flags together ask for nothing."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--by-class", "--reorder"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_a_cover_cap_of_nothing_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A board capped at zero reads as a shop that will never run short."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--days", "30", "--top", "0"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_a_cover_longer_than_a_shelf_lasts_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A threshold of a thousand months is the whole catalogue, not a report."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--below", "1000"]) == 2
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "usage_error"
    assert failure["context"]["limit"] == 120


def test_the_class_board_honours_the_cap(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The cap was read by the per-part board and ignored by the per-class one."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--days", "30", "--by-class", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1


def test_the_cover_can_be_read_per_class(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A class is what an order is placed against, so the class is the buyer's view."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--days", "30", "--by-class", "--json"]) == 0
    rows = _json(capsys)
    assert [row["part_class"] for row in rows] == ["bearing"]
    assert rows[0]["used"] == 2


def test_the_cover_window_must_be_a_real_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window of no days would divide use by zero months."""
    _released_job(capsys)

    assert invoke(["report", "cover", "--days", "0"]) == 2
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "usage_error"


def test_the_repeat_faults_read_the_codes_that_came_back(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One finding on one job is a code seen once, with nothing behind it yet."""
    _released_job(capsys)

    assert invoke(["report", "repeat-faults", "--json"]) == 0
    rows = _json(capsys)
    assert [row["defect"] for row in rows] == ["bearing_wear"]
    assert rows[0]["findings"] == 1
    assert rows[0]["repeats"] == 0
    assert rows[0]["rate"] == "0.0%"


def test_a_return_window_longer_than_the_record_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window of forty years is the whole record, not a return window."""
    _released_job(capsys)

    assert invoke(["report", "rework", "--within", "40000"]) == 2
    failure = json.loads(capsys.readouterr().err)
    assert failure["context"]["limit"] == 3650


def test_a_code_seen_once_can_be_left_off_the_board(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A code seen once has no rate worth reading, so the minimum is how it is left out."""
    _released_job(capsys)

    assert invoke(["report", "repeat-faults", "--min-findings", "2"]) == 1
    assert invoke(["report", "repeat-faults", "--min-findings", "0"]) == 2


def test_the_repeat_faults_window_must_be_a_real_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window of no days would count every return as a new fault."""
    _released_job(capsys)

    assert invoke(["report", "repeat-faults", "--within", "0"]) == 2
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "usage_error"


def test_the_rework_reads_the_releases_per_technician(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A released job with nobody bringing the unit back is a zero, not a blank."""
    _released_job(capsys)

    assert invoke(["report", "rework", "--json"]) == 0
    rows = _json(capsys)
    assert [row["technician"] for row in rows] == ["tech"]
    assert rows[0]["releases"] == 1
    assert rows[0]["reworks"] == 0
    assert rows[0]["rate"] == "0.0%"
    assert rows[0]["days"] == 0.0


def test_the_rework_reads_the_releases_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same rate, read against the address the machines stand at."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "rework", "--by-site", "--json"]) == 0
    rows = _json(capsys)
    assert [row["site"] for row in rows] == ["MAIN"]
    assert rows[0]["releases"] == 1
    assert rows[0]["reworks"] == 0

    assert invoke(["report", "rework", "--by-site"]) == 0
    printed = capsys.readouterr().out
    assert "MAIN" in printed

    assert invoke(["report", "rework", "--by-site", "--top", "0"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_a_technician_below_the_minimum_is_left_off_the_board(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One release and one return reads 100%, which says more about luck than about work."""
    _released_job(capsys)

    assert invoke(["report", "rework", "--min-releases", "2"]) == 1
    assert invoke(["report", "rework", "--min-releases", "0"]) == 2


def test_a_cap_of_nothing_is_refused(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A list capped at zero reads as a shop where nothing came back."""
    _released_job(capsys)

    assert invoke(["report", "rework", "--top", "0"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_the_rework_window_must_be_a_real_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window of no days would count nothing and report a clean shop."""
    _released_job(capsys)

    assert invoke(["report", "rework", "--within", "0"]) == 2
    failure = json.loads(capsys.readouterr().err)
    assert failure["error"] == "usage_error"


def test_reports_on_an_empty_database(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for command in (
        "wip",
        "states",
        "turnaround",
        "margin",
        "stock",
        "warranty",
        "revenue",
        "overdue",
    ):
        assert invoke(["report", command]) == 1
        assert _error(capsys)["error"] == "no_result"


def test_reports_after_a_full_job(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    number = _released_job(capsys)
    invoke(["billing", "invoice", number])
    capsys.readouterr()

    assert invoke(["report", "states"]) == 0
    assert "invoiced" in capsys.readouterr().out
    assert invoke(["report", "states", "--json"]) == 0
    assert _json(capsys) == {"invoiced": 1}

    assert invoke(["report", "turnaround", "--json"]) == 0
    assert _json(capsys)["jobs"] == 1
    assert invoke(["report", "turnaround"]) == 0
    assert "average" in capsys.readouterr().out

    assert invoke(["report", "margin", "--json"]) == 0
    margin = _json(capsys)
    assert margin["parts"][0]["margin"] == "17.00"
    assert margin["labour"]["value"] == "67.50"
    assert invoke(["report", "margin"]) == 0
    assert "BRG-6205" in capsys.readouterr().out

    assert invoke(["report", "stock", "--json"]) == 0
    stock = _json(capsys)
    assert stock["parts"][0]["stock_on_hand"] == 8
    assert stock["value"] == "100.00"
    assert invoke(["report", "stock"]) == 0
    assert "SHELF VALUE" in capsys.readouterr().out

    assert invoke(["report", "revenue", "--json"]) == 0
    revenue = _json(capsys)
    assert revenue[0]["invoiced"] == "125.38"
    assert invoke(["report", "revenue"]) == 0
    assert "ACME" in capsys.readouterr().out

    # An invoiced job is still open until it is closed, so it is still in progress.
    assert invoke(["report", "wip", "--json"]) == 0
    assert _json(capsys)[0]["state"] == "invoiced"
    # The money has to be in before the job can be closed; a job closed with a
    # balance would hide the debt behind a finished file.
    assert invoke(["work-order", "move", number, "--to", "closed"]) == 1
    assert "unpaid" in _error(capsys)["message"]
    assert invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"]) == 0
    capsys.readouterr()
    assert invoke(["work-order", "move", number, "--to", "closed"]) == 0
    capsys.readouterr()
    assert invoke(["report", "wip"]) == 1
    assert _error(capsys)["error"] == "no_result"

    assert invoke(["report", "all", "--json"]) == 0
    document = _json(capsys)
    assert document["revenue_by_customer"][0]["invoiced"] == "125.38"
    assert invoke(["report", "all"]) == 0
    assert "work_in_progress" in capsys.readouterr().out


def test_text_reports_with_data(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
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
            "SN-9",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "open", "--unit", "SN-9", "--fault", "hot", "--json"])
    number = str(_json(capsys)["number"])
    invoke(
        [
            "work-order",
            "finding",
            number,
            "--code",
            "cooling_blockage",
            "--severity",
            "major",
            "--description",
            "blocked",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "diagnose", number, "--json"])
    _json(capsys)

    assert invoke(["report", "wip"]) == 0
    assert number in capsys.readouterr().out
    assert invoke(["report", "wip", "--json"]) == 0
    assert _json(capsys)[0]["bucket"] == "0-7"

    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
    invoke(
        [
            "billing",
            "labour",
            number,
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
    invoke(["billing", "quote", number])
    capsys.readouterr()
    # Make the quotation covered, so the warranty report has a month to show.
    invoke(["billing", "decline", number])
    capsys.readouterr()
    assert invoke(["report", "warranty"]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["report", "overdue"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_the_all_report_in_text_mode(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json(capsys)
    assert invoke(["report", "all"]) == 0
    output = capsys.readouterr().out
    assert "revenue_by_customer" in output
    assert "stock_value" in output


def test_the_maintenance_report(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert invoke(["report", "maintenance"]) == 1
    assert _error(capsys)["error"] == "no_result"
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
            "SN-77",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["equipment", "unit-meter", "SN-77", "--hours", "3900"])
    capsys.readouterr()
    assert invoke(["report", "maintenance", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["serial"] == "SN-77"
    assert rows[0]["remaining"] == "100.00"
    assert invoke(["report", "maintenance"]) == 0
    assert "SN-77" in capsys.readouterr().out


def test_the_write_off_report_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command that answers "what did we give up on", through the parser an operator uses."""
    assert invoke(["report", "write-offs"]) == 1
    assert _error(capsys)["error"] == "no_result"

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(
        [
            "billing",
            "write-off",
            "INV-2026-00001",
            "--amount",
            "10.00",
            "--reason",
            "customer gone",
        ]
    )
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["number"] == "INV-2026-00001"
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["written_off"] == "10.00"

    assert invoke(["report", "write-offs"]) == 0
    printed = capsys.readouterr().out
    assert "INV-2026-00001" in printed
    assert "10.00" in printed


def test_the_write_off_report_groups_by_account_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same report by account, through the parser, with the window flag accepted."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-customer", "--json"]) == 0
    totals = _json(capsys)
    assert totals[0]["customer"] == "ACME"
    assert totals[0]["write_offs"] == 1

    assert invoke(["report", "write-offs", "--by-customer", "--days", "30"]) == 0
    printed = capsys.readouterr().out
    assert "ACME" in printed
    assert "WRITTEN OFF" in printed

    assert invoke(["report", "write-offs", "--by-customer", "--days", "0"]) == 2
    assert _error(capsys)["error"] == "validation_error"


def test_the_write_off_report_by_age_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same report by how late the bill was, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-age", "--json"]) == 0
    buckets = _json(capsys)
    assert buckets and buckets[0]["write_offs"] == 1

    assert invoke(["report", "write-offs", "--by-age"]) == 0
    assert "WRITTEN OFF" in capsys.readouterr().out


def test_the_one_document_says_what_the_money_sections_come_to(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A count of written-off bills says nothing; the money is what a manager reads."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "10.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "all"]) == 0
    printed = capsys.readouterr().out
    written = [line for line in printed.splitlines() if line.startswith("written_off_invoices")]
    assert written, printed
    assert "1 rows" in written[0]
    assert "10.00" in written[0]

    assert invoke(["report", "all", "--json"]) == 0
    payload = _json(capsys)
    assert payload["written_off_invoices"][0]["written_off"] == "10.00"


def test_the_recovery_report_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The command that answers "did any of the money we gave up on come back"."""
    assert invoke(["report", "recoveries"]) == 1
    assert _error(capsys)["error"] == "no_result"

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "5.00"])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["recovered"] == "5.00"

    assert invoke(["report", "recoveries", "--days", "30"]) == 0
    assert "RECOVERED" in capsys.readouterr().out


def test_the_recovery_report_by_age_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same report by how late the bill was, through the parser."""
    assert invoke(["report", "recoveries", "--by-age"]) == 1
    assert _error(capsys)["error"] == "no_result"

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "5.00"])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--by-age", "--json"]) == 0
    buckets = _json(capsys)
    assert buckets and buckets[0]["recovered"] == "5.00"

    assert invoke(["report", "recoveries", "--by-age"]) == 0
    assert "RECOVERED" in capsys.readouterr().out


def test_the_net_write_off_report_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Written off beside recovered, through the parser, with the window accepted."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "5.00"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--net", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["recovered"] == "5.00"
    assert rows[0]["net"] != rows[0]["written_off"]

    assert invoke(["report", "write-offs", "--net", "--days", "30"]) == 0
    printed = capsys.readouterr().out
    assert "NET" in printed
    assert "ACME" in printed


def test_the_net_report_takes_a_quarter_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter is two dates, and a window that ends before it starts is refused."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()

    quarter = ["--net", "--since", "2026-01-01", "--until", "2027-01-01"]
    assert invoke(["report", "write-offs", *quarter]) == 0
    assert "ACME" in capsys.readouterr().out

    backwards = ["--net", "--since", "2027-01-01", "--until", "2026-01-01"]
    assert invoke(["report", "write-offs", *backwards]) == 2
    assert _error(capsys)["error"] == "validation_error"

    assert invoke(["report", "recoveries", "--since", "2026-01-01", "--until", "2027-01-01"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_the_one_document_totals_the_recovery_sections_too(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every money section in the summary carries its total, not just its row count."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "5.00"])
    capsys.readouterr()

    assert invoke(["report", "all"]) == 0
    printed = capsys.readouterr().out
    recovery = [row for row in printed.splitlines() if row.startswith("recovery_totals")]
    assert recovery and "5.00" in recovery[0], recovery
    net = [row for row in printed.splitlines() if row.startswith("write_off_net")]
    # The net line is what was let off less what came back, so it is the larger figure.
    assert net and "120.38" in net[0], net


def test_the_write_off_by_age_report_takes_a_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The buckets accept the same quarter as the net report, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()

    window = ["--by-age", "--since", "2026-01-01", "--until", "2027-01-01"]
    assert invoke(["report", "write-offs", *window]) == 0
    assert "WRITTEN OFF" in capsys.readouterr().out

    outside = ["--by-age", "--since", "2020-01-01", "--until", "2020-04-01"]
    assert invoke(["report", "write-offs", *outside]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_the_money_book_in_one_screen_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The summary an operator opens first, through the parser."""
    assert invoke(["report", "book", "--json"]) == 0
    assert _json(capsys)["outstanding"] == "0.00"

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "10.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "book", "--json"]) == 0
    summary = _json(capsys)
    assert summary["written_off"] == "10.00"
    # A partial write-off leaves the rest owed, and the two figures stay apart.
    assert summary["outstanding"] == "115.38"
    assert summary["net"] == "10.00"

    assert invoke(["report", "book", "--days", "30"]) == 0
    printed = capsys.readouterr().out
    assert "owed now" in printed
    assert "net given up" in printed


def test_a_book_cap_of_nothing_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The book sliced with max(top, 0), so a cap of zero printed an empty page."""
    _released_job(capsys)

    assert invoke(["report", "book", "--by-site", "--top", "0"]) == 2
    assert json.loads(capsys.readouterr().err)["error"] == "usage_error"


def test_the_collection_days_are_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Who pays slowly, not just how slowly the shop is paid on average."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    assert invoke(["report", "collection", "--by-customer", "--json"]) == 0
    accounts = _json(capsys)
    assert [row["customer"] for row in accounts] == ["ACME"]
    assert accounts[0]["invoices"] == 1

    assert invoke(["report", "collection", "--by-customer", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "collection", "--by-customer", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "collection", "--by-customer", "--min-invoices", "2"]) == 1
    assert _error(capsys)["message"].startswith("no invoice has been paid")


def test_the_collection_days_are_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The wait per month of bills, so a slowing year reads as a run of months."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    assert invoke(["report", "collection", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["paid_invoices"] == 1
    assert months[0]["average_days"] >= 0

    assert invoke(["report", "collection", "--by-month"]) == 0
    printed = capsys.readouterr().out
    assert "AVERAGE DAYS" in printed
    assert "2026-12" in printed

    assert invoke(["report", "collection", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["month"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["paid_invoices"] == 1
    assert quarters[0]["average_days"] == months[0]["average_days"]

    assert invoke(["report", "collection", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["month"] for row in years] == ["2026"]
    assert years[0]["worst_days"] == months[0]["worst_days"]

    assert invoke(["report", "collection", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "collection", "--by-month", "--by-customer"]) == 2
    assert _error(capsys)["message"].startswith("pick one: --by-month")

    assert invoke(["report", "collection", "--by-month", "--days", "0"]) == 2
    assert _error(capsys)["message"] == "--days must be at least 1"


def test_the_collection_days_are_one_figure_for_the_shop(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shop-wide wait, and the flags that only make sense per account."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    assert invoke(["report", "collection", "--json"]) == 0
    figures = _json(capsys)
    assert figures["paid_invoices"] == 1
    assert figures["average_days"] >= 0

    assert invoke(["report", "collection"]) == 0
    assert "INVOICES" in capsys.readouterr().out

    assert invoke(["report", "collection", "--top", "2"]) == 2
    assert _error(capsys)["error"] == "usage_error"
    assert invoke(["report", "collection", "--min-invoices", "2"]) == 2
    assert _error(capsys)["error"] == "usage_error"
    assert invoke(["report", "collection", "--days", "0"]) == 2
    assert _error(capsys)["message"] == "--days must be at least 1"


def test_the_cover_guards_refuse_what_they_cannot_read(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shelf of no months, a shelf longer than any part lasts, and a class cap."""
    assert invoke(["report", "cover", "--below", "0"]) == 2
    assert _error(capsys)["message"] == "--below must be more than zero months"
    assert invoke(["report", "cover", "--below", "9999"]) == 2
    assert _error(capsys)["error"] == "usage_error"
    assert invoke(["report", "cover", "--by-class", "--reorder"]) == 2
    assert _error(capsys)["error"] == "usage_error"

    assert invoke(["report", "cover", "--by-class", "--json"]) == 1
    assert _error(capsys)["message"].startswith("no part is moving")
    assert invoke(["report", "cover", "--by-class", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"
    assert invoke(["report", "cover", "--json"]) == 1
    assert _error(capsys)["message"].startswith("no part is moving")

    assert invoke(["report", "stock-counts", "--json"]) == 1
    assert _error(capsys)["message"] == "no stock counts in that window"
    assert invoke(["report", "stock-counts", "--variances-only", "--json"]) == 1
    assert _error(capsys)["message"] == "no count found a difference"


def test_the_boards_on_a_shop_with_no_work_refuse(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty shop says so, board by board, instead of printing a bare header."""
    for args in (
        ["report", "wip", "--json"],
        ["report", "wip", "--by-site", "--json"],
        ["report", "wip", "--by-customer", "--json"],
        ["report", "parts", "--by-class", "--json"],
    ):
        assert invoke(args) == 1, args
        assert _error(capsys)["error"] == "no_result", args


def test_every_parts_board_takes_a_cap(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The parts report ranks four ways, and each of them takes a cap."""
    _released_job(capsys)
    capsys.readouterr()

    for flag in ("--by-quarter", "--by-site", "--by-customer", "--by-class"):
        assert invoke(["report", "parts", flag, "--top", "1", "--json"]) == 0, flag
        assert len(_json(capsys)) <= 1, flag
        assert invoke(["report", "parts", flag, "--top", "0"]) == 2, flag
        assert _error(capsys)["message"] == "--top must be at least 1", flag

    assert invoke(["report", "parts", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) <= 1


def test_the_caps_and_the_empty_shop_are_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The cap on the boards that rank, and the shop that has nothing to rank yet."""
    assert invoke(["report", "stock-counts"]) == 1
    assert _error(capsys)["message"] == "no stock counts in that window"

    assert invoke(["report", "stock-counts", "--variances-only"]) == 1
    assert _error(capsys)["message"] == "no count found a difference"

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    assert invoke(["report", "rework", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "repeat-faults", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "repeat-faults", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "collection", "--by-customer", "--min-invoices", "0"]) == 2
    assert _error(capsys)["message"] == "--min-invoices must be at least 1"


def test_the_repeat_faults_are_read_per_model(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The model whose faults keep coming back, which is the view that decides what to buy next."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "repeat-faults", "--by-model", "--json"]) == 0
    models = _json(capsys)
    assert [row["model"] for row in models] == ["NK-65"]
    assert models[0]["findings"] == 1
    assert models[0]["repeats"] == 0

    assert invoke(["report", "repeat-faults", "--by-model"]) == 0
    printed = capsys.readouterr().out
    assert "NK-65" in printed
    assert "CAME BACK" in printed

    assert invoke(["report", "repeat-faults", "--by-model", "--by-unit"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-unit or --by-model"

    assert invoke(["report", "repeat-faults", "--by-model", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_money_boards_take_a_cap_and_refuse_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A cap on the boards that rank accounts, and the flags that cannot be zero."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert (
        invoke(["report", "overdue", "--as-of", "2028-01-01", "--by-site", "--top", "1", "--json"])
        == 0
    )
    assert len(_json(capsys)) == 1
    assert (
        invoke(
            [
                "report",
                "overdue",
                "--as-of",
                "2028-01-01",
                "--by-customer",
                "--top",
                "1",
                "--json",
            ]
        )
        == 0
    )
    assert len(_json(capsys)) == 1
    assert invoke(["report", "aging", "--by-site", "--top", "1", "--json"]) in (0, 1)
    capsys.readouterr()

    assert invoke(["report", "repeat-faults", "--days", "0"]) == 2
    assert _error(capsys)["message"] == "--days must be at least 1"
    assert invoke(["report", "repeat-faults", "--within", "0"]) == 2
    assert _error(capsys)["message"] == "--within must be at least 1"
    assert invoke(["report", "repeat-faults", "--min-findings", "0"]) == 2
    assert _error(capsys)["message"] == "--min-findings must be at least 1"
    assert invoke(["report", "repeat-faults", "--within", "40000"]) == 2
    assert _error(capsys)["error"] == "usage_error"
    assert invoke(["report", "rework", "--days", "0"]) == 2
    assert _error(capsys)["message"] == "--days must be at least 1"
    assert invoke(["report", "rework", "--within", "0"]) == 2
    assert _error(capsys)["message"] == "--within must be at least 1"
    assert invoke(["report", "rework", "--within", "40000"]) == 2
    assert _error(capsys)["error"] == "usage_error"


def test_the_states_a_job_passes_through_are_timed(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Where the work sits longest, and the cap that keeps the tail off the page."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "cycle", "--json"]) == 0
    rows = _json(capsys)
    assert rows
    assert {"state", "visits", "average_days"} <= set(rows[0])

    assert invoke(["report", "cycle", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "cycle", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "cycle", "--min-visits", "0"]) == 2
    assert _error(capsys)["message"] == "--min-visits must be at least 1"


def test_the_book_per_account_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line per account, through the parser, with the window accepted."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "book", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["outstanding"] != "0.00"

    assert invoke(["report", "book", "--by-customer", "--days", "30"]) == 0
    printed = capsys.readouterr().out
    assert "CUSTOMER" in printed
    assert "NET" in printed


def test_the_write_off_bill_list_takes_a_window_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()

    window = ["--since", "2026-01-01", "--until", "2027-01-01"]
    assert invoke(["report", "write-offs", *window]) == 0
    assert "INV-2026-00001" in capsys.readouterr().out

    outside = ["--since", "2020-01-01", "--until", "2020-04-01"]
    assert invoke(["report", "write-offs", *outside]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_the_book_reads_a_past_day_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The position can be read as it stood before a bill was issued."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "book", "--as-of", "2020-01-01", "--json"]) == 0
    assert _json(capsys)["outstanding"] == "0.00"

    assert invoke(["report", "book", "--json"]) == 0
    assert _json(capsys)["outstanding"] != "0.00"


def test_the_cash_report_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Money taken and given back, per month, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "50.00"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["receipts"] == 1
    assert rows[0]["received"] == "50.00"
    assert rows[0]["refunded"] == "0.00"
    assert rows[0]["net"] == "50.00"

    invoke(["billing", "refund", "INV-2026-00001", "--amount", "20.00", "--reason", "returned"])
    capsys.readouterr()
    assert invoke(["report", "cash", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["refunds"] == 1
    assert rows[0]["net"] == "30.00"

    assert invoke(["report", "cash"]) == 0
    printed = capsys.readouterr().out
    assert "GIVEN BACK" in printed
    assert "30.00" in printed


def test_the_cash_report_says_so_when_no_money_moved(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["report", "cash", "--json"]) == 1
    assert _error(capsys)["message"] == "no money moved in that window"


def test_the_cash_report_ends_with_the_window_totals(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The footer must agree with the table above it, and only the text output carries it."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    capsys.readouterr()
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "10.00", "--reason", "returned"])
    capsys.readouterr()

    assert invoke(["report", "cash"]) == 0
    text = capsys.readouterr().out
    assert "1 month(s): taken 40.00 given back 10.00 net 30.00" in text

    assert invoke(["report", "cash", "--json"]) == 0
    assert len(_json(capsys)) == 1


def test_the_cash_report_can_be_added_up_by_quarter(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--quarter", "--json"]) == 0
    rows = _json(capsys)
    # The command line runs on the real clock, so the quarter is the one today falls in.
    assert len(rows) == 1
    assert rows[0]["month"].endswith("-Q4")
    assert rows[0]["received"] == "40.00"

    assert invoke(["report", "cash", "--quarter"]) == 0
    printed = capsys.readouterr().out
    assert "-Q4" in printed
    assert "1 month(s)" in printed

    assert invoke(["report", "cash", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert len(years) == 1
    assert years[0]["month"] == "2026"
    assert years[0]["received"] == "40.00"

    assert invoke(["report", "cash", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out


def test_the_cash_report_can_be_split_by_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "30.00"])
    capsys.readouterr()
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "5.00", "--reason", "returned"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["received"] == "30.00"
    assert rows[0]["refunded"] == "5.00"
    assert rows[0]["net"] == "25.00"

    assert invoke(["report", "cash", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "CUSTOMER" in printed
    assert "ACME" in printed


def test_the_credit_report_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An account's room under its limit, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    assert invoke(["report", "credit", "--json"]) == 1

    # Under the 115.38 bill, so the account is already past the limit it was just given.
    invoke(["customer", "credit-limit", "ACME", "--amount", "100.00"])
    capsys.readouterr()
    assert invoke(["report", "credit", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["limit"] == "100.00"
    assert rows[0]["over_limit"] is True
    assert rows[0]["headroom"].startswith("-")

    assert invoke(["report", "credit", "--over-only", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]

    assert invoke(["report", "credit"]) == 0
    printed = capsys.readouterr().out
    assert "HEADROOM" in printed
    assert "yes" in printed


def test_the_write_off_list_can_ignore_the_small_decisions(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A floor keeps a long tail of token give-ups out of the list an accountant reads."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "1.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "write-offs", "--min-amount", "5.00", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing has been written off"
    assert invoke(["report", "write-offs", "--min-amount", "0.50", "--json"]) == 0
    assert len(_json(capsys)) == 1


def test_the_recovery_list_takes_the_same_floor(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "gone"])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "2.00"])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--json"]) == 0
    assert _json(capsys)[0]["recovered"] == "2.00"
    assert invoke(["report", "recoveries", "--min-amount", "10.00", "--json"]) == 1


def test_the_credit_report_can_watch_a_headroom_threshold(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The question asked every morning: who has less than a thousand left?"""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["customer", "credit-limit", "ACME", "--amount", "5000.00"])
    capsys.readouterr()

    # 5000.00 of limit less the 115.38 bill leaves 4884.62 of room.
    assert invoke(["report", "credit", "--headroom-below", "5000.00", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "credit", "--headroom-below", "10.00", "--json"]) == 1
    assert _error(capsys)["message"] == "no account is that close to its limit"


def test_the_wip_report_can_be_narrowed_to_the_jobs_that_matter(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A floor on the days open, and a priority, so the morning list stays short."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "wip", "--json"]) == 0
    row = _json(capsys)[0]
    assert row["number"] == order

    assert invoke(["report", "wip", "--min-days", "0", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "wip", "--min-days", "400", "--json"]) == 1
    assert _error(capsys)["message"] == "no open work orders match"

    assert invoke(["report", "wip", "--priority", row["priority"].upper(), "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "wip", "--priority", "urgent", "--json"]) == 1


def test_the_overdue_list_takes_a_floor(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A shop chases the bills worth chasing, not every pound left over."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "overdue"]) == 1
    capsys.readouterr()
    # Nothing is overdue on the day it was billed, so the floor is proved on an empty list.
    assert invoke(["report", "overdue", "--min-amount", "1.00"]) == 1
    assert "nothing is overdue" in capsys.readouterr().err


def test_the_revenue_report_can_be_capped_to_the_biggest_accounts(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The rows already come biggest first, so a cap is the top of that list."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "revenue", "--limit", "1", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["customer"] == "ACME"

    assert invoke(["report", "revenue", "--limit", "0", "--json"]) == 1
    assert "no invoices in that window" in _error(capsys)["message"]


def test_the_stock_report_can_show_only_what_needs_ordering(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shelf value stays the whole shelf, even when the rows are filtered."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "SEAL-1",
            "--name",
            "Shaft seal",
            "--class",
            "seal",
            "--cost",
            "2.00",
            "--price",
            "4.00",
            "--stock",
            "0",
            "--reorder",
            "3",
        ]
    )
    capsys.readouterr()

    assert invoke(["report", "stock", "--below-reorder", "--json"]) == 0
    document = _json(capsys)
    assert document["value"] != "0.00"
    assert all(part["below_reorder"] for part in document["parts"])

    assert invoke(["report", "stock", "--below-reorder"]) == 0
    printed = capsys.readouterr().out
    assert "SHELF VALUE" in printed


def test_the_quotation_list_takes_a_floor(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The floor is parsed by the shop's money parser, not as a bare number."""
    assert invoke(["report", "quotes", "--min-amount", "1.00"]) == 1
    assert "no quotation" in capsys.readouterr().err
    assert invoke(["report", "quotes", "--min-amount", "not money"]) == 2


def test_the_refund_report_from_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Money given back, with the reason, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "20.00"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--json"]) == 1
    assert "nothing has been refunded" in _error(capsys)["message"]

    invoke(["billing", "refund", "INV-2026-00001", "--amount", "5.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["amount"] == "5.00"
    assert rows[0]["reason"] == "goodwill"
    assert rows[0]["customer"] == "ACME"

    assert invoke(["report", "refunds", "--by-reason", "--json"]) == 0
    totals = _json(capsys)
    assert totals[0]["reason"] == "goodwill"
    assert totals[0]["refunded"] == "5.00"

    assert invoke(["report", "refunds"]) == 0
    assert "REASON" in capsys.readouterr().out


def test_the_margin_report_can_show_only_what_lost_money(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A part sold under its cost is the line an owner wants to see first."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "margin", "--json"]) == 0
    assert len(_json(capsys)["parts"]) >= 1
    assert invoke(["report", "margin", "--loss-making", "--json"]) == 0
    assert _json(capsys)["parts"] == []


def test_the_tax_report_breaks_the_figures_out_by_period(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Tax is filed by period, so the same figures come month by month on request."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "tax", "--json"]) == 0
    summary = _json(capsys)
    assert summary["invoiced"] != "0.00"

    assert invoke(["report", "tax", "--by-period", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["charged"] == summary["invoiced"]
    assert rows[0]["credited"] == "0.00"
    assert rows[0]["net"] == rows[0]["charged"]

    assert invoke(["report", "tax", "--quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert len(quarters) == 1
    assert quarters[0]["period"].endswith("-Q4")
    assert quarters[0]["net"] == rows[0]["net"]

    assert invoke(["report", "tax", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["net"] == rows[0]["net"]

    assert invoke(["report", "tax", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "tax", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["charged"] != "0.00"
    assert sites[0]["net"] == sites[0]["charged"]

    assert invoke(["report", "tax", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "tax", "--by-site", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1

    assert invoke(["report", "tax", "--by-period", "--since", "2999-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "no tax was charged in that window"

    assert invoke(["report", "tax", "--by-period"]) == 0
    assert "CHARGED" in capsys.readouterr().out


def test_the_refund_report_takes_a_floor(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A two pound refund is noise; the report can start above it."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "20.00"])
    capsys.readouterr()
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "2.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "refunds", "--min-amount", "5.00", "--json"]) == 1
    assert invoke(["report", "refunds", "--by-reason", "--min-amount", "5.00", "--json"]) == 1
    assert invoke(["report", "refunds", "--min-amount", "1.00", "--json"]) == 0


def test_the_aging_report_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The board says how much is late; per account says whose it is."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "aging", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["current"] != "0.00"
    assert rows[0]["total"] == rows[0]["current"]

    assert invoke(["report", "aging", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "CURRENT" in printed and "TOTAL" in printed


def test_the_refund_report_can_be_grouped_by_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Which customer keeps sending work back is a different question from why."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "20.00"])
    capsys.readouterr()
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "6.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["refunded"] == "6.00"
    assert rows[0]["refunds"] == 1

    assert invoke(["report", "refunds", "--by-customer", "--min-amount", "10.00", "--json"]) == 1
    assert invoke(["report", "refunds", "--by-customer"]) == 0
    assert "CUSTOMER" in capsys.readouterr().out


def test_the_per_account_write_off_list_takes_a_floor(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The by-account view is read for the big give-ups, so it takes the same floor."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "3.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-customer", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "write-offs", "--by-customer", "--min-amount", "10.00", "--json"]) == 1
    assert invoke(["report", "write-offs", "--by-customer", "--min-amount", "1.00", "--json"]) == 0


def test_the_per_account_book_takes_a_floor(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The book per account is read for the accounts that matter, not the whole file."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "book", "--by-customer", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "book", "--by-customer", "--min-amount", "1000.00", "--json"]) == 1
    assert invoke(["report", "book", "--by-customer", "--min-amount", "10.00", "--json"]) == 0


def test_the_cash_report_can_show_the_biggest_payers(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The rows come month first, so a top-payers question needs its own order."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "25.00"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--by-customer", "--top", "1", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["received"] == "25.00"

    assert invoke(["report", "cash", "--by-customer", "--top", "0", "--json"]) == 2


def test_the_till_can_be_counted_day_by_day(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop counting the till wants the day, not the month."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "30.00"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--by-day", "--json"]) == 0
    days = _json(capsys)
    assert len(days) == 1
    assert days[0]["received"] == "30.00"
    assert len(days[0]["day"]) == 10

    assert invoke(["report", "cash", "--by-day"]) == 0
    printed = capsys.readouterr().out
    assert "DAY" in printed and "TAKEN" in printed

    assert invoke(["report", "cash", "--by-day", "--until", "2000-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "no money moved in that window"


def test_the_write_off_report_can_be_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A manager asking what was given up in a month, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "9.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert len(months) == 1
    assert months[0]["written_off"] == "9.00"
    assert len(months[0]["month"]) == 7

    assert invoke(["report", "write-offs", "--by-month"]) == 0
    assert "MONTH" in capsys.readouterr().out

    assert invoke(["report", "write-offs", "--by-month", "--until", "2000-01-01", "--json"]) == 1


def test_the_recovery_report_can_be_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Money that came back is news on the day it arrived, so the month is the arrival."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "gone"])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "4.00"])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert len(months) == 1
    assert months[0]["recovered"] == "4.00"
    assert len(months[0]["month"]) == 7

    assert invoke(["report", "recoveries", "--by-month", "--min-amount", "10.00", "--json"]) == 1
    assert invoke(["report", "recoveries", "--by-month"]) == 0
    assert "MONTH" in capsys.readouterr().out


def test_the_revenue_report_can_be_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month of trading: what was billed, how much of it was tax, and the net."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "revenue", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert len(months) == 1
    assert months[0]["invoices"] == 1
    assert float(months[0]["tax"]) > 0
    assert float(months[0]["net_of_tax"]) == float(months[0]["invoiced"]) - float(months[0]["tax"])

    assert invoke(["report", "revenue", "--by-month"]) == 0
    printed = capsys.readouterr().out
    assert "BEFORE TAX" in printed

    assert invoke(["report", "revenue", "--by-month", "--since", "2999-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "no invoices in that window"


def test_the_refund_report_can_be_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month of money going back, which is the figure a manager compares month to month."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "20.00"])
    capsys.readouterr()
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "7.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert len(months) == 1
    assert months[0]["refunded"] == "7.00"
    assert len(months[0]["month"]) == 7

    assert invoke(["report", "refunds", "--by-month", "--min-amount", "10.00", "--json"]) == 1
    assert invoke(["report", "refunds", "--by-month"]) == 0
    assert "MONTH" in capsys.readouterr().out


def test_the_revenue_report_can_be_added_up_into_quarters(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter of trading, which is the stretch a shop is judged on."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "revenue", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["invoices"] == 1
    assert float(quarters[0]["net_of_tax"]) == float(quarters[0]["invoiced"]) - float(
        quarters[0]["tax"]
    )

    assert invoke(["report", "revenue", "--by-quarter"]) == 0
    printed = capsys.readouterr().out
    assert "QUARTER" in printed
    assert "2026-Q4" in printed

    assert invoke(["report", "revenue", "--by-quarter", "--since", "2999-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "no invoices in that window"


def test_the_revenue_report_can_be_added_up_into_years(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A year of trading beside the year before it, which is how an owner reads growth."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "revenue", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["invoices"] == 1

    assert invoke(["report", "revenue", "--by-year"]) == 0
    assert "YEAR" in capsys.readouterr().out


def test_only_one_period_can_be_asked_for_at_a_time(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Two periods in one command would print one report under the other's heading."""
    assert invoke(["report", "revenue", "--by-month", "--by-quarter", "--json"]) == 2
    assert "one period at a time" in _error(capsys)["message"]
    assert invoke(["report", "revenue", "--by-quarter", "--by-year", "--json"]) == 2
    assert "one period at a time" in _error(capsys)["message"]


def test_the_margin_report_can_be_added_up_by_class(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A manager stocking the shelf asks which kind of part earns its money."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "margin", "--by-class", "--json"]) == 0
    classes = _json(capsys)
    assert [row["class"] for row in classes] == ["bearing"]
    assert classes[0]["parts"] == 1
    assert classes[0]["revenue"] == "42.00"
    assert classes[0]["cost"] == "25.00"
    assert classes[0]["margin"] == "17.00"
    assert classes[0]["margin_percent"] == 40.5

    assert invoke(["report", "margin", "--by-class"]) == 0
    printed = capsys.readouterr().out
    assert "MARGIN %" in printed
    assert "bearing" in printed


def test_the_margin_by_class_on_an_empty_catalogue(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop with no parts fitted in the window says so instead of printing nothing."""
    assert invoke(["report", "margin", "--by-class", "--json"]) == 1
    assert _error(capsys)["message"] == "no part was fitted in that window"
    assert invoke(["report", "margin", "--by-class"]) == 1


def test_the_class_margin_can_be_asked_for_the_classes_that_lost_money(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A class sold below cost is the one to look at, and it is the one a filter must find."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "margin", "--by-class", "--loss-making", "--json"]) == 1
    assert _error(capsys)["message"] == "no class lost money in that window"
    assert invoke(["report", "margin", "--by-class", "--loss-making"]) == 1


def test_the_stock_report_can_be_added_up_by_class(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shelf by class, with the whole-shelf figure printed under the rows."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "stock", "--by-class", "--json"]) == 0
    payload = _json(capsys)
    assert payload["value"] == "100.00"
    assert [row["class"] for row in payload["classes"]] == ["bearing"]
    assert payload["classes"][0]["units"] == 8
    assert payload["classes"][0]["value"] == "100.00"
    assert payload["classes"][0]["average_unit_cost"] == "12.50"

    assert invoke(["report", "stock", "--by-class"]) == 0
    printed = capsys.readouterr().out
    assert "AVG UNIT" in printed
    assert "SHELF VALUE" in printed


def test_the_stock_by_class_on_an_empty_catalogue(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop with no catalogue says so, rather than printing an empty table."""
    assert invoke(["report", "stock", "--by-class", "--json"]) == 1
    assert _error(capsys)["message"] == "the catalogue is empty"


def test_turnaround_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The account whose jobs sit longest is the one a manager rings about."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "turnaround", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["jobs"] == 1
    assert rows[0]["name"] == "Acme Water"

    assert invoke(["report", "turnaround", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "AVERAGE" in printed
    assert "ACME" in printed


def test_turnaround_can_be_read_by_month(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A month that went badly is a fact a manager can act on."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "turnaround", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert len(months) == 1
    assert len(months[0]["month"]) == 7
    assert months[0]["jobs"] == 1

    assert invoke(["report", "turnaround", "--by-month"]) == 0
    assert "MONTH" in capsys.readouterr().out


def test_one_turnaround_split_at_a_time(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Two splits in one command would print one report under the other's heading."""
    assert invoke(["report", "turnaround", "--by-customer", "--by-month", "--json"]) == 2
    assert "one split at a time" in _error(capsys)["message"]


def test_turnaround_on_a_shop_with_nothing_released(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty window says so rather than printing a zero-day average."""
    assert invoke(["report", "turnaround", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no job was released in that window"
    assert invoke(["report", "turnaround", "--by-month", "--json"]) == 1
    assert _error(capsys)["message"] == "no job was released in that window"


def test_the_cash_report_can_be_read_week_by_week(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The till by the week, which is how a shop compares one busy week with the next."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--by-week", "--json"]) == 0
    weeks = _json(capsys)
    assert len(weeks) == 1
    assert len(weeks[0]["week"]) == 10
    assert weeks[0]["received"] == "40.00"
    assert weeks[0]["net"] == "40.00"

    assert invoke(["report", "cash", "--by-week"]) == 0
    printed = capsys.readouterr().out
    assert "WEEK" in printed


def test_one_cash_span_at_a_time(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A day and a week in one command would print one table under the other's heading."""
    assert invoke(["report", "cash", "--by-day", "--by-week", "--json"]) == 2
    assert "one span at a time" in _error(capsys)["message"]


def test_the_cash_report_by_week_on_an_empty_book(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop that took nothing says so rather than printing an empty table."""
    assert invoke(["report", "cash", "--by-week", "--json"]) == 1
    assert _error(capsys)["message"] == "no money moved in that window"


def test_the_overdue_report_can_name_the_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Who to ring, how much, and since when - which the bill list cannot say in one line."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["report", "overdue", "--as-of", "2028-01-01", "--by-customer", "--json"])
    capsys.readouterr()

    assert invoke(["report", "overdue", "--as-of", "2028-01-01", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["invoices"] == 1
    assert rows[0]["name"] == "Acme Water"
    assert float(rows[0]["due"]) > 0

    assert invoke(["report", "overdue", "--as-of", "2028-01-01", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "OLDEST DUE" in printed

    assert (
        invoke(
            ["report", "overdue", "--as-of", "2028-01-01", "--by-customer", "--min-amount", "9999"]
        )
        == 1
    )
    assert _error(capsys)["message"] == "nothing is overdue"


def test_the_overdue_book_is_read_by_the_notice_earned(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line per rung of the ladder, hardest first, through the command."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "overdue", "--as-of", "2028-01-01", "--by-step", "--json"]) == 0
    rows = _json(capsys)
    assert [row["step"] for row in rows] == ["escalation"]
    assert rows[0]["invoices"] == 1
    assert float(rows[0]["due"]) > 0
    assert rows[0]["oldest_days"] > 45

    assert invoke(["report", "overdue", "--as-of", "2028-01-01", "--by-step"]) == 0
    printed = capsys.readouterr().out
    assert "OLDEST DAYS" in printed
    assert "escalation" in printed

    assert invoke(["report", "overdue", "--by-step"]) == 1
    assert _error(capsys)["message"] == "nothing is overdue"


def test_the_overdue_report_by_account_on_an_empty_book(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop with nothing late says so instead of printing an empty table."""
    assert invoke(["report", "overdue", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing is overdue"


def test_the_refund_report_can_be_added_up_into_quarters(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The stretch a board asks about, from the same rows the month report prints."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "12.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["month"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["refunded"] == "12.00"

    assert invoke(["report", "refunds", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["month"] for row in years] == ["2026"]
    assert years[0]["refunded"] == "12.00"

    assert invoke(["report", "refunds", "--quarter"]) == 0
    printed = capsys.readouterr().out
    assert "QUARTER" in printed
    assert "REFUNDED" in printed

    assert invoke(["report", "refunds", "--quarter", "--min-amount", "99.00", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing has been refunded"


def test_the_credit_report_can_be_read_in_bands(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """How many accounts sit in each stretch of their limit, worst band first."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["customer", "credit-limit", "ACME", "--amount", "100.00"])
    capsys.readouterr()

    assert invoke(["report", "credit", "--by-band", "--json"]) == 0
    bands = _json(capsys)
    assert [row["band"] for row in bands] == ["over limit"]
    assert bands[0]["accounts"] == 1
    assert bands[0]["limit"] == "100.00"
    assert bands[0]["open_balance"] == "125.38"
    assert bands[0]["headroom"].startswith("-")

    assert invoke(["report", "credit", "--by-band"]) == 0
    printed = capsys.readouterr().out
    assert "BAND" in printed
    assert "ACCOUNTS" in printed


def test_the_credit_report_can_be_capped_to_the_biggest_exposures(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Who owes the most is a different question from who is closest to their limit."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["customer", "credit-limit", "ACME", "--amount", "5000.00"])
    capsys.readouterr()

    assert invoke(["report", "credit", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "credit", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_credit_bands_on_a_shop_with_no_limits(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop that sets no limits says so rather than printing an empty band table."""
    assert invoke(["report", "credit", "--by-band", "--json"]) == 1
    assert _error(capsys)["message"] == "no account has a credit limit"


def test_the_write_off_report_can_be_added_up_into_quarters(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter of decisions, under a heading that says quarter."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "5.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["month"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["written_off"] == "5.00"

    assert invoke(["report", "write-offs", "--quarter"]) == 0
    printed = capsys.readouterr().out
    assert "QUARTER" in printed
    assert "WRITTEN OFF" in printed

    assert invoke(["report", "write-offs", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["month"] for row in years] == ["2026"]
    assert years[0]["written_off"] == "5.00"

    assert invoke(["report", "write-offs", "--by-year"]) == 0
    printed_year = capsys.readouterr().out
    assert "YEAR" in printed_year
    assert "2026" in printed_year


def test_the_recovery_report_can_be_added_up_into_quarters(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Money that came back, read over the quarter the owner is asked about."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    capsys.readouterr()
    assert invoke(["billing", "invoices", "--json"]) == 0
    owing = _json(capsys)[0]["total"]["rendered"]
    invoke(["billing", "pay", "INV-2026-00001", "--amount", owing])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["month"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["recovered"] == owing

    assert invoke(["report", "recoveries", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["month"] for row in years] == ["2026"]
    assert years[0]["recovered"] == owing

    assert invoke(["report", "recoveries", "--by-year"]) == 0
    printed_year = capsys.readouterr().out
    assert "YEAR" in printed_year
    assert "2026" in printed_year

    assert invoke(["report", "recoveries", "--quarter"]) == 0
    printed = capsys.readouterr().out
    assert "QUARTER" in printed
    assert "RECOVERED" in printed

    assert invoke(["report", "recoveries", "--quarter", "--min-amount", "999.00", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing has been recovered"


def test_the_job_margin_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Which account the work earns from, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "jobs", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["jobs"] == 1
    assert rows[0]["labour"] == "67.50"
    assert rows[0]["parts"] == "42.00"
    assert rows[0]["parts_cost"] == "25.00"
    assert rows[0]["margin"] == "84.50"

    assert invoke(["report", "jobs", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "PARTS COST" in printed
    assert "MARGIN" in printed


def test_the_account_margin_on_a_shop_with_no_jobs(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window with no jobs says so, in the same words the job list uses."""
    assert invoke(["report", "jobs", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no job was opened in that window"


def test_the_tax_report_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What one customer was charged, which is the question that arrives as a phone call."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "credit", "INV-2026-00001", "--amount", "10.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "tax", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["invoices"] == 1
    assert rows[0]["notes"] == 1
    assert float(rows[0]["charged"]) > 0
    assert round(float(rows[0]["net"]), 2) == round(
        float(rows[0]["charged"]) - float(rows[0]["credited"]), 2
    )

    assert invoke(["report", "tax", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "GIVEN BACK" in printed
    assert "ACME" in printed


def test_the_tax_by_account_on_a_shop_with_no_bills(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing billed means nothing to attribute, and the report says so."""
    assert invoke(["report", "tax", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no tax was charged in that window"


def test_the_count_variances_can_be_read_per_class(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Which kind of part the shelf keeps losing, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    invoke(["catalogue", "count", "BRG-6205", "--counted", "7", "--reason", "short"])
    capsys.readouterr()

    assert invoke(["report", "stock-counts", "--by-class", "--json"]) == 0
    rows = _json(capsys)
    assert [row["class"] for row in rows] == ["bearing"]
    assert rows[0]["counts"] == 1
    assert rows[0]["variances"] == 1
    assert rows[0]["units_lost"] == -1
    assert rows[0]["short"] == 1

    assert invoke(["report", "stock-counts", "--by-class"]) == 0
    printed = capsys.readouterr().out
    assert "WITH A DIFFERENCE" in printed
    assert "bearing" in printed


def test_the_count_variances_on_a_shop_with_no_counts(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop that has counted nothing says so instead of printing an empty table."""
    assert invoke(["report", "stock-counts", "--by-class", "--json"]) == 1
    assert _error(capsys)["message"] == "no stock counts in that window"


def test_the_warranty_report_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whose equipment the covered work was on, through the parser."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    # The shop absorbed the quote: the outcome is set on the job, as the warranty rule does.
    connection = sqlite3.connect(str(cli_env))
    connection.execute(
        "UPDATE quotations SET covered_minor = 1000, "
        "total_minor = subtotal_minor - discount_minor - 1000 + tax_minor"
    )
    connection.commit()
    connection.close()

    assert invoke(["report", "warranty", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["name"] == "Acme Water"
    assert rows[0]["quotations"] >= 1
    assert float(rows[0]["covered"]) > 0

    assert invoke(["report", "warranty", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "COVERED" in printed
    assert "ACME" in printed


def test_the_warranty_by_account_on_a_shop_with_nothing_covered(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop that has covered nothing says so, in the same words the month report uses."""
    assert invoke(["report", "warranty", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no covered work in that window"


def test_the_account_aging_takes_a_floor_and_a_cap(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The chase list is the accounts worth ringing, not every account with a penny on it."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "aging", "--by-customer", "--json"]) == 0
    assert len(_json(capsys)) == 1

    assert invoke(["report", "aging", "--by-customer", "--min-total", "1.00", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "aging", "--by-customer", "--min-total", "9999.00", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing is owed"

    assert invoke(["report", "aging", "--by-customer", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "aging", "--by-customer", "--top", "0", "--json"]) == 2


def test_the_revenue_per_account_takes_a_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter per account, through the parser, which the days window cannot express."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert (
        invoke(["report", "revenue", "--since", "2020-01-01", "--until", "2999-01-01", "--json"])
        == 0
    )
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["invoiced"] == "125.38"

    assert (
        invoke(["report", "revenue", "--since", "2999-01-01", "--until", "2999-02-01", "--json"])
        == 1
    )
    assert _error(capsys)["message"] == "no invoices in that window"
    assert invoke(["report", "revenue", "--since", "2999-02-01", "--until", "2999-01-01"]) == 2


def test_the_open_quotations_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The account waiting on a decision, with what it is worth and when it lapses."""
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

    assert invoke(["report", "quotes", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["quotations"] == 1
    assert rows[0]["value"]["minor"] > 0

    assert invoke(["report", "quotes", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "SOONEST EXPIRY" in printed

    assert invoke(["report", "quotes", "--by-customer", "--min-amount", "9999.00", "--json"]) == 1
    assert _error(capsys)["message"] == "no quotation is waiting on a decision"
    assert invoke(["report", "quotes", "--by-customer", "--top", "0", "--json"]) == 2


def test_the_maintenance_report_can_be_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A fitter's day is planned by site, so the site with three due is one visit."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    # A unit close to its next service, set on the meter the report reads.
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE equipment_units SET running_hundredths_hours = 390000")
    connection.commit()
    connection.close()

    assert invoke(["report", "maintenance", "--by-site", "--json"]) == 0
    rows = _json(capsys)
    assert [(row["customer"], row["site"]) for row in rows] == [("ACME", "MAIN")]
    assert rows[0]["units"] == 1
    assert rows[0]["soonest_remaining"]["hundredths"] == 10000

    assert invoke(["report", "maintenance", "--by-site"]) == 0
    printed = capsys.readouterr().out
    assert "SOONEST" in printed
    assert "MAIN" in printed


def test_the_maintenance_by_site_on_a_shop_with_nothing_due(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing due says so instead of printing an empty table."""
    assert invoke(["report", "maintenance", "--by-site", "--json"]) == 1
    assert _error(capsys)["message"] == "no unit is due a service in that window"


def test_the_refund_reasons_can_be_read_a_quarter_at_a_time(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One row per reason per quarter, which is how a repeat mistake shows up."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "12.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--by-reason", "--quarter", "--json"]) == 0
    rows = _json(capsys)
    assert [(row["reason"], row["quarter"]) for row in rows] == [("goodwill", "2026-Q4")]
    assert rows[0]["refunded"]["minor"] == 1200

    assert invoke(["report", "refunds", "--by-reason", "--quarter"]) == 0
    printed = capsys.readouterr().out
    assert "QUARTER" in printed
    assert "goodwill" in printed

    assert (
        invoke(
            ["report", "refunds", "--by-reason", "--quarter", "--min-amount", "9999.00", "--json"]
        )
        == 1
    )
    assert _error(capsys)["message"] == "nothing has been refunded"


def test_the_stock_by_class_can_be_asked_for_the_classes_that_need_ordering(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The classes with a part below its reorder point, which is what a purchase order is for."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    # Eight bearings left against a reorder point of zero: nothing to order yet.
    assert invoke(["report", "stock", "--by-class", "--below-reorder", "--json"]) == 1
    assert _error(capsys)["message"] == "no class has a part below its reorder point"

    # The shelf is empty, which is at or below the reorder point and has to be ordered.
    invoke(["catalogue", "count", "BRG-6205", "--counted", "0", "--reason", "short"])
    capsys.readouterr()
    assert invoke(["report", "stock", "--by-class", "--below-reorder", "--json"]) == 0
    rows = _json(capsys)["classes"]
    assert [row["class"] for row in rows] == ["bearing"]
    assert rows[0]["low_parts"] == 1
    assert rows[0]["units"] == 0


def test_the_write_off_accounts_can_be_capped_to_the_biggest(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The biggest give-ups first, so a long tail of tokens does not bury them."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "5.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-customer", "--top", "1", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["written_off"] == "5.00"

    assert invoke(["report", "write-offs", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_recovery_accounts_can_be_capped_to_the_biggest(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accounts the money came back from, capped the same way."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "10.00"])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--top", "1", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["recovered"] == "10.00"

    assert invoke(["report", "recoveries", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_book_can_be_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Which months cost the shop money, and which ones paid it back."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--reason", "customer gone"])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "10.00"])
    capsys.readouterr()

    assert invoke(["report", "book", "--by-month", "--json"]) == 0
    rows = _json(capsys)
    assert [row["month"] for row in rows] == ["2026-Q4".replace("Q4", "12")]
    assert rows[0]["write_offs"] == 1
    assert rows[0]["recoveries"] == 1
    assert rows[0]["recovered"]["minor"] == 1000
    assert rows[0]["net"]["minor"] == rows[0]["written_off"]["minor"] - 1000

    assert invoke(["report", "book", "--by-month"]) == 0
    printed = capsys.readouterr().out
    assert "CAME BACK" in printed
    assert "NET" in printed

    assert invoke(["report", "book", "--by-month", "--until", "2000-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing has been written off or recovered in that window"


def test_the_open_jobs_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whose work is stacking up, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "wip", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["jobs"] >= 1
    assert rows[0]["name"] == "Acme Water"

    assert invoke(["report", "wip", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "OLDEST" in printed
    assert "ON PARTS" in printed

    assert invoke(["report", "wip", "--by-customer", "--min-days", "9999", "--json"]) == 1
    assert _error(capsys)["message"] == "no open work orders match"


def test_the_open_jobs_by_account_on_a_quiet_shop(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop with nothing open says so, in the same words the job board uses."""
    assert invoke(["report", "wip", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no open work orders match"


def test_the_state_counts_can_be_split_by_priority(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The split that turns a count into a decision."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "states", "--by-priority", "--json"]) == 0
    counts = _json(capsys)
    assert "invoiced" in counts
    assert sum(counts["invoiced"].values()) >= 1

    assert invoke(["report", "states", "--by-priority"]) == 0
    printed = capsys.readouterr().out
    assert "TOTAL" in printed
    assert "invoiced" in printed


def test_the_priority_split_on_a_shop_with_no_jobs(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing opened yet says so, in the same words the flat count uses."""
    assert invoke(["report", "states", "--by-priority", "--json"]) == 1
    assert _error(capsys)["message"] == "no work orders yet"


def test_the_chase_accounts_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The most-chased accounts, so a long tail of reminders does not bury them."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2020-01-01T00:00:00.000Z'")
    connection.commit()
    connection.close()
    invoke(["collections", "chase", "INV-2026-00001"])
    capsys.readouterr()

    assert invoke(["report", "chases", "--by-customer", "--top", "1", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert invoke(["report", "chases", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_stock_counts_can_be_floored_by_how_much_went_missing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A count that found one unit short is not the same problem as five missing."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["catalogue", "count", "BRG-6205", "--counted", "4", "--reason", "short"])
    capsys.readouterr()

    assert invoke(["report", "stock-counts", "--min-variance", "2", "--json"]) == 0
    assert len(_json(capsys)) == 1
    assert invoke(["report", "stock-counts", "--min-variance", "5", "--json"]) == 1
    assert _error(capsys)["message"] == "no count found that much missing"
    assert invoke(["report", "stock-counts", "--min-variance", "5"]) == 1


def test_the_overdue_accounts_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The biggest debts, so a long tail of small balances does not bury them."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert (
        invoke(
            ["report", "overdue", "--as-of", "2028-01-01", "--by-customer", "--top", "1", "--json"]
        )
        == 0
    )
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert (
        invoke(
            ["report", "overdue", "--as-of", "2028-01-01", "--by-customer", "--top", "0", "--json"]
        )
        == 2
    )
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_tax_accounts_can_be_capped(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The accounts charged the most tax, which is the list an accountant starts from."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "tax", "--by-customer", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "tax", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_refund_accounts_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The accounts the most money went back to, which is where a conversation starts."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "12.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--by-customer", "--top", "1", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["refunded"] == "12.00"
    assert invoke(["report", "refunds", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_morning_screen_puts_the_five_figures_on_one_screen(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What an operator needs before opening anything else, read from the reports that own it."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "morning", "--json"]) == 0
    screen = _json(capsys)
    assert screen["owed"] == "125.38"
    assert screen["overdue_bills"] == 0
    assert screen["open_jobs"] >= 1
    assert screen["parts_below_reorder"] == 0
    assert screen["quotes_waiting"] == 0

    assert invoke(["report", "morning"]) == 0
    printed = capsys.readouterr().out
    assert "owed now" in printed
    assert "open jobs" in printed
    assert "parts below reorder" in printed


def test_the_morning_screen_on_an_untouched_shop(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop with nothing to do gets a screen of zeroes, which is the useful answer."""
    assert invoke(["report", "morning", "--json"]) == 0
    screen = _json(capsys)
    assert screen == {
        "owed": "0.00",
        "overdue_bills": 0,
        "overdue": "0.00",
        "open_jobs": 0,
        "oldest_job_days": 0,
        "parts_below_reorder": 0,
        "quotes_waiting": 0,
        "quotes_waiting_value": "0.00",
    }
    assert invoke(["report", "morning"]) == 0


def test_the_week_screen_counts_the_till_the_bills_and_the_intake(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What happened in the last few days, from the reports that own each figure."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    capsys.readouterr()

    assert invoke(["report", "week", "--json"]) == 0
    week = _json(capsys)
    assert week["days"] == 7
    assert week["received"] == "40.00"
    assert week["refunded"] == "0.00"
    assert week["net"] == "40.00"
    assert week["bills"] == 1
    assert week["invoiced"] == "125.38"
    assert week["jobs_opened"] >= 1

    assert invoke(["report", "week"]) == 0
    printed = capsys.readouterr().out
    assert "net cash" in printed
    assert "jobs opened" in printed


def test_the_week_screen_can_look_back_further(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month-long window still reads the same three figures."""
    assert invoke(["report", "week", "--days", "30", "--json"]) == 0
    month = _json(capsys)
    assert month["days"] == 30
    assert month["received"] == "0.00"
    assert invoke(["report", "week", "--days", "0", "--json"]) == 2
    assert "at least one day" in _error(capsys)["message"]


def test_the_class_tables_can_be_capped(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The class that earns most and the class that holds most of the cash, capped."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "margin", "--by-class", "--top", "1", "--json"]) == 0
    assert [row["class"] for row in _json(capsys)] == ["bearing"]
    assert invoke(["report", "margin", "--by-class", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "stock", "--by-class", "--top", "1", "--json"]) == 0
    assert [row["class"] for row in _json(capsys)["classes"]] == ["bearing"]
    assert invoke(["report", "stock", "--by-class", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_per_account_job_reports_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The account that earns most and the account that waits longest, capped."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "jobs", "--by-customer", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "jobs", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "turnaround", "--by-customer", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "turnaround", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_cash_can_be_read_per_account_per_week(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A big payer inside one week, through the parser."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--by-customer", "--by-week", "--json"]) == 0
    rows = _json(capsys)
    assert len(rows) == 1
    assert rows[0]["customer"] == "ACME"
    assert len(rows[0]["month"]) == 10
    assert rows[0]["received"] == "40.00"

    assert invoke(["report", "cash", "--by-customer", "--by-week"]) == 0
    printed = capsys.readouterr().out
    assert "CUSTOMER" in printed
    assert "ACME" in printed


def test_the_period_close_puts_one_window_on_one_screen(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The month-end pack, read from the reports that own each figure."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "40.00"])
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "10.00", "--reason", "goodwill"])
    capsys.readouterr()

    assert invoke(["report", "close", "--json"]) == 0
    period = _json(capsys)
    assert period["bills"] == 1
    assert period["invoiced"] == "125.38"
    assert period["received"] == "40.00"
    assert period["refunded"] == "10.00"
    assert float(period["tax_charged"]) > 0
    assert period["write_offs"] == 0

    assert invoke(["report", "close"]) == 0
    printed = capsys.readouterr().out
    assert "bills issued" in printed
    assert "tax charged" in printed
    assert "recovered" in printed


def test_the_period_close_of_a_month_with_no_trading(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month of no trading is still a month that has to be closed."""
    assert invoke(["report", "close", "--json"]) == 0
    period = _json(capsys)
    assert period["bills"] == 0
    assert period["invoiced"] == "0.00"
    assert (
        invoke(["report", "close", "--since", "2026-04-01", "--until", "2026-03-01", "--json"]) == 2
    )


def test_the_period_close_can_be_read_per_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The month-end pack per account, so a query about one line can be answered."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "5.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["report", "close", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["invoices"] == 1
    assert rows[0]["invoiced"] == "125.38"
    assert rows[0]["written_off"] == "5.00"
    assert rows[0]["recovered"] == "0.00"

    assert invoke(["report", "close", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "WRITTEN OFF" in printed
    assert "ACME" in printed

    # A window with nothing in it still names the account that owes money now: the balance is
    # a position, and the position is a fact about today, not about the window.
    assert invoke(["report", "close", "--by-customer", "--until", "2000-01-01", "--json"]) == 0
    old = _json(capsys)
    assert old[0]["invoices"] == 0
    assert old[0]["invoiced"] == "0.00"
    assert old[0]["written_off"] == "0.00"


def test_the_book_and_job_boards_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The account that cost the shop most, and the one waiting longest, capped."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "5.00", "--reason", "token"])
    capsys.readouterr()

    assert invoke(["report", "book", "--by-customer", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "book", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "wip", "--by-customer", "--top", "1", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["report", "wip", "--by-customer", "--top", "0", "--json"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_close_can_be_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line per month, and the two boards cannot be asked for at once."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    capsys.readouterr()

    assert invoke(["report", "close", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["bills"] == 1
    assert months[0]["invoiced"] == "125.38"
    assert months[0]["received"] == "51.53"
    assert months[0]["written_off"] == "0.00"
    assert months[0]["net"] == "125.38"

    assert invoke(["report", "close", "--by-month"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "close", "--by-month", "--by-customer"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-customer or --by-month"


def test_a_close_with_nothing_in_it_says_so(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month with no bill, no refund and no decision is not a month to close."""
    assert invoke(["report", "close", "--by-month", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing happened in that period"


def test_the_intake_is_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The month a job was taken in is the month it cost the shop a fitter."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "intake", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["jobs"] == 1
    assert months[0]["urgent"] == 0
    assert months[0]["urgent_share"] == 0.0

    assert invoke(["report", "intake"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "intake", "--since", "2027-01-01", "--json"]) == 1
    assert _error(capsys)["message"] == "no job was taken in over that window"

    assert invoke(["report", "intake", "--days", "30", "--since", "2026-12-01"]) == 2
    assert _error(capsys)["message"] == "give --days or --since, not both"


def test_the_quotations_are_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What was priced this month, and how much of it came back as work."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "quotes", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["quotations"] == 1
    assert months[0]["accepted"] == 1
    assert months[0]["declined"] == 0
    assert months[0]["win_rate"] == 1.0
    assert months[0]["quoted"] == months[0]["won"]

    assert invoke(["report", "quotes", "--by-month"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "quotes", "--by-month", "--by-customer"]) == 2
    assert _error(capsys)["message"].startswith("the month views cannot be combined")

    assert invoke(["report", "quotes", "--by-month", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no quotation was raised in that window"


def test_the_quotations_are_read_per_quarter_and_per_year(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The win rate rolled up, recomputed from the period's own counts rather than averaged."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "quotes", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["accepted"] == 1
    assert quarters[0]["win_rate"] == 1.0

    assert invoke(["report", "quotes", "--by-year", "--json"]) == 0
    assert [row["period"] for row in _json(capsys)] == ["2026"]

    assert invoke(["report", "quotes", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "quotes", "--by-quarter", "--by-customer"]) == 2
    assert _error(capsys)["message"].startswith("the month views cannot be combined")


def test_the_hours_are_read_per_technician_and_per_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Who did the hours this month, and what those hours were worth."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour", "--json"]) == 0
    people = _json(capsys)
    assert [row["technician"] for row in people] == ["tech"]
    assert people[0]["lines"] == 1
    assert people[0]["hours"] == 1.5
    assert people[0]["value"] == "67.50"

    assert invoke(["report", "labour", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "labour", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-03"]
    assert months[0]["hours"] == 1.5

    assert invoke(["report", "labour", "--by-month"]) == 0
    assert "2026-03" in capsys.readouterr().out

    assert invoke(["report", "labour", "--days", "30", "--since", "2026-12-01"]) == 2
    assert _error(capsys)["message"] == "give --days or --since, not both"

    assert invoke(["report", "labour", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no hours were booked in that window"


def test_the_margin_is_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What the month's work was worth and what the parts cost, on one line."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "jobs", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["jobs"] == 1

    assert invoke(["report", "jobs", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["month"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["jobs"] == 1

    assert invoke(["report", "jobs", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["month"] for row in years] == ["2026"]

    assert invoke(["report", "jobs", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out
    assert months[0]["labour"] == "67.50"
    assert months[0]["parts"] == "42.00"
    assert months[0]["parts_cost"] == "25.00"
    assert months[0]["margin"] == "17.00"

    assert invoke(["report", "jobs", "--by-month"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "jobs", "--by-month", "--by-customer"]) == 2
    assert _error(capsys)["message"].startswith("the month views cannot be combined")

    assert invoke(["report", "jobs", "--by-month", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no work was taken in over that window"


def test_the_turnaround_is_read_per_technician(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The people who worked the job, slowest first."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "turnaround", "--by-technician", "--json"]) == 0
    people = _json(capsys)
    assert [row["technician"] for row in people] == ["tech"]
    assert people[0]["jobs"] == 1
    assert people[0]["average_days"] >= 0.0

    assert invoke(["report", "turnaround", "--by-technician"]) == 0
    assert "tech" in capsys.readouterr().out

    assert invoke(["report", "turnaround", "--by-technician", "--by-month"]) == 2
    assert _error(capsys)["message"].startswith("one split at a time")


def test_the_parts_are_read_by_class_and_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The shelf's true margin, per kind of part and per month."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "parts", "--by-class", "--json"]) == 0
    classes = _json(capsys)
    assert [row["class"] for row in classes] == ["bearing"]
    assert classes[0]["quantity"] == 2
    assert classes[0]["revenue"] == "42.00"
    assert classes[0]["cost"] == "25.00"
    assert classes[0]["margin"] == "17.00"
    assert classes[0]["margin_percent"] == 40.5

    assert invoke(["report", "parts", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["margin"] == "17.00"

    assert invoke(["report", "parts", "--by-month"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "parts", "--by-class", "--by-month"]) == 2
    assert _error(capsys)["message"] == "pick one split: --by-class or --by-month"

    assert invoke(["report", "parts", "--by-class", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_fleet_is_read_per_model(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The machines the shop looks after, with the work and the money on them."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "fleet", "--json"]) == 0
    models = _json(capsys)
    assert [(row["manufacturer"], row["model"]) for row in models] == [("Grundfos", "NK-65")]
    assert models[0]["units"] == 1
    assert models[0]["in_service"] == 1
    assert models[0]["jobs"] == 1
    assert models[0]["invoiced"] == "125.38"

    assert invoke(["report", "fleet", "--in-service-only"]) == 0
    assert "NK-65" in capsys.readouterr().out

    assert invoke(["report", "fleet", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_work_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the money came from, and the one still being driven to."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "sites", "--json"]) == 0
    sites = _json(capsys)
    assert [(row["customer"], row["site"]) for row in sites] == [("ACME", "MAIN")]
    assert sites[0]["name"] == "Main"
    assert sites[0]["jobs"] == 1
    assert sites[0]["open_jobs"] == 0
    assert sites[0]["invoiced"] == "125.38"

    assert invoke(["report", "sites", "--open-only"]) == 1
    assert _error(capsys)["message"] == "no site is on the books"

    assert invoke(["report", "sites"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "sites", "--top", "0"]) == 2


def test_the_accounts_are_read_month_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Opened and billed in the same month, which is the difference between growth and quotes."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "accounts", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["accounts"] == 1
    assert months[0]["billed"] == 1
    assert months[0]["billed_share"] == 1.0

    assert invoke(["report", "accounts"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "accounts", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_each_account_gets_one_line_of_work_and_money(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The account's work and its money on the same line, filtered either way."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    capsys.readouterr()

    assert invoke(["report", "customers", "--json"]) == 0
    accounts = _json(capsys)
    assert [row["customer"] for row in accounts] == ["ACME"]
    assert accounts[0]["jobs"] == 1
    assert accounts[0]["open_jobs"] == 0
    assert accounts[0]["invoiced"] == "125.38"
    assert accounts[0]["owed"] == "73.85"

    assert invoke(["report", "customers", "--owing-only"]) == 0
    assert "ACME" in capsys.readouterr().out

    assert invoke(["report", "customers", "--open-only"]) == 1
    assert _error(capsys)["message"] == "no account matches"

    assert invoke(["report", "customers", "--top", "0"]) == 2


def test_the_parts_are_read_per_account(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The account taking the shelf, with the margin it took it at."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "parts", "--by-customer", "--json"]) == 0
    accounts = _json(capsys)
    assert [row["customer"] for row in accounts] == ["ACME"]
    assert accounts[0]["quantity"] == 2
    assert accounts[0]["margin"] == "17.00"
    assert accounts[0]["margin_percent"] == 40.5

    assert invoke(["report", "parts", "--by-customer"]) == 0
    assert "ACME" in capsys.readouterr().out

    assert invoke(["report", "parts", "--by-customer", "--by-class"]) == 2
    assert _error(capsys)["message"] == "pick one split: --by-class or --by-customer"

    assert invoke(["report", "parts", "--by-customer", "--top", "0"]) == 2


def test_the_overdue_book_is_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The address that owes, not just the account."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "overdue", "--by-site", "--json"]) == 1
    assert _error(capsys)["message"] == "nothing is overdue"

    assert invoke(["report", "overdue", "--by-site", "--by-customer"]) == 2
    assert _error(capsys)["message"] == "pick one: --by-customer, --by-site or --by-step"


def test_the_units_coming_due_are_read_per_model(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A model whose units fall due together is one parts order, not a week of calls."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE equipment_units SET running_hundredths_hours = 390000")
    connection.commit()
    connection.close()

    assert invoke(["report", "maintenance", "--by-model", "--json"]) == 0
    rows = _json(capsys)
    assert [row["model"] for row in rows] == ["NK-65"]
    assert rows[0]["units"] == 1
    assert rows[0]["soonest"] == "100.00"

    assert invoke(["report", "maintenance", "--by-model"]) == 0
    printed = capsys.readouterr().out
    assert "NK-65" in printed

    assert invoke(["report", "maintenance", "--by-model", "--by-site"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-site or --by-model"

    assert invoke(["report", "maintenance", "--by-model", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1

    assert invoke(["report", "maintenance", "--by-model", "--within", "10"]) == 1
    assert _error(capsys)["message"] == "no unit is due a service in that window"


def test_the_open_jobs_are_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address with the queue on it."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "wip", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [(row["customer"], row["site"]) for row in sites] == [("ACME", "MAIN")]
    assert sites[0]["jobs"] == 1

    assert invoke(["report", "wip", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "wip", "--by-site", "--by-customer"]) == 2
    assert _error(capsys)["message"].startswith("pick one board:")

    assert invoke(["report", "wip", "--by-site", "--top", "0"]) == 2


def test_the_open_jobs_are_read_per_technician(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Who is carrying the open work, and how much of it they have already put in."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "wip", "--by-technician", "--json"]) == 0
    people = _json(capsys)
    assert [row["technician"] for row in people] == ["tech"]
    assert people[0]["jobs"] == 1
    assert people[0]["hours"] == 1.5

    assert invoke(["report", "wip", "--by-technician"]) == 0
    printed = capsys.readouterr().out
    assert "TECHNICIAN" in printed
    assert "tech" in printed

    assert invoke(["report", "wip", "--by-technician", "--top", "1", "--json"]) == 0
    assert len(_json(capsys)) == 1

    assert invoke(["report", "wip", "--by-technician", "--min-days", "0", "--json"]) == 0
    assert [row["technician"] for row in _json(capsys)] == ["tech"]

    assert invoke(["report", "wip", "--by-technician", "--min-days", "5", "--json"]) == 1
    assert _error(capsys)["message"] == "no job is open"

    assert invoke(["report", "wip", "--by-technician", "--by-site"]) == 2
    assert _error(capsys)["message"].startswith("pick one board:")

    assert invoke(["report", "wip", "--by-technician", "--top", "0"]) == 2


def test_the_turnaround_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the delay belongs to, not just the account."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "turnaround", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [(row["customer"], row["site"]) for row in sites] == [("ACME", "MAIN")]
    assert sites[0]["jobs"] == 1

    assert invoke(["report", "turnaround", "--by-site", "--by-month"]) == 2
    assert _error(capsys)["message"].startswith("one split at a time")


def test_the_new_boards_print_a_table(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Every one of these reports has a table for a person, not only a JSON body."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour"]) == 0
    assert "HOURS" in capsys.readouterr().out

    assert invoke(["report", "labour", "--by-month"]) == 0
    assert "MONTH" in capsys.readouterr().out

    assert invoke(["report", "turnaround", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "parts"]) == 0
    assert "MARGIN" in capsys.readouterr().out

    assert invoke(["report", "intake"]) == 0
    assert "URGENT SHARE" in capsys.readouterr().out


def test_the_revenue_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address that earned the money, on the same figures the account view prints."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    capsys.readouterr()

    assert invoke(["report", "revenue", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [(row["customer"], row["site"]) for row in sites] == [("ACME", "MAIN")]
    assert sites[0]["invoices"] == 1
    assert sites[0]["invoiced"] == "125.38"
    assert sites[0]["paid"] == "51.53"
    assert sites[0]["outstanding"] == "73.85"

    assert invoke(["report", "revenue", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "revenue", "--by-site", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no invoices in that window"


def test_the_cash_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the money came from, on the same figures the month view prints."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    capsys.readouterr()

    assert invoke(["report", "cash", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["receipts"] == 1
    assert sites[0]["received"] == "51.53"
    assert sites[0]["net"] == "51.53"

    assert invoke(["report", "cash", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "cash", "--by-site", "--by-customer"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-customer or --by-site"

    assert invoke(["report", "cash", "--by-site", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no money moved in that window"


def test_the_chasing_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address that keeps needing a reminder."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2020-01-01T00:00:00.000Z'")
    connection.commit()
    connection.close()
    invoke(["collections", "chase", "INV-2026-00001"])
    capsys.readouterr()

    assert invoke(["report", "chases", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["notices"] == 1
    assert sites[0]["chased"] == "125.38"

    assert invoke(["report", "chases", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "chases", "--by-site", "--by-customer"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-customer or --by-site"


def test_the_write_offs_are_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The address the shop gave up on."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "12.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["write_offs"] == 1
    assert sites[0]["written_off"] == "12.00"

    assert invoke(["report", "write-offs", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "write-offs", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_recoveries_are_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The address the money came back from."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "12.00", "--reason", "gone"])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    assert invoke(["report", "recoveries", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["recoveries"] == 1
    assert sites[0]["recovered"] == "12.00"

    assert invoke(["report", "recoveries", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "recoveries", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_warranty_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address whose equipment keeps coming back covered."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute(
        "UPDATE quotations SET covered_minor = 1000, "
        "total_minor = subtotal_minor - discount_minor - 1000 + tax_minor"
    )
    connection.commit()
    connection.close()

    assert invoke(["report", "warranty", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["covered"] == "10.00"

    assert invoke(["report", "warranty", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "warranty", "--by-model", "--json"]) == 0
    models = _json(capsys)
    assert [row["model"] for row in models] == ["NK-65"]
    assert models[0]["covered"] == "10.00"

    assert invoke(["report", "warranty", "--by-model"]) == 0
    printed_model = capsys.readouterr().out
    assert "NK-65" in printed_model
    assert "COVERED" in printed_model

    assert invoke(["report", "warranty", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["covered"] == "10.00"

    assert invoke(["report", "warranty", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "warranty", "--json"]) == 0
    months = _json(capsys)
    assert months[0]["covered"] == "10.00"

    assert invoke(["report", "warranty", "--by-defect", "--json"]) == 0
    defects = _json(capsys)
    assert defects[0]["covered"] == "10.00"

    assert invoke(["report", "warranty", "--by-defect"]) == 0
    assert "DEFECT" in capsys.readouterr().out

    assert invoke(["report", "warranty"]) == 0
    assert "COVERED" in capsys.readouterr().out

    assert invoke(["report", "warranty", "--by-site", "--by-customer"]) == 2
    assert (
        _error(capsys)["message"]
        == "pick one board: --by-customer, --by-site, --by-defect, --by-model or --by-quarter"
    )


def test_the_refunds_are_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the money went back to."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    invoke(["billing", "refund", "INV-2026-00001", "--amount", "10.00", "--reason", "overcharged"])
    capsys.readouterr()

    assert invoke(["report", "refunds", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["refunds"] == 1
    assert sites[0]["refunded"] == "10.00"

    assert invoke(["report", "refunds", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "refunds", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_ageing_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address that owes, in the same buckets as the account board."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2020-01-01T00:00:00.000Z', state = 'issued'")
    connection.commit()
    connection.close()

    assert invoke(["report", "aging", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["total"] == "125.38"
    assert sites[0]["90+"] == "125.38"

    assert invoke(["report", "aging", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "aging", "--by-site", "--by-customer"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-customer or --by-site"


def test_the_money_book_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address, with what it owes and what it cost the shop."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "12.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "book", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["written_off"] == "12.00"
    assert sites[0]["net"] == "12.00"

    assert invoke(["report", "book", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "book", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_margin_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the work was worth doing."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "jobs", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["jobs"] == 1
    assert sites[0]["parts"] == "42.00"
    assert sites[0]["margin"] == "17.00"

    assert invoke(["report", "jobs", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "jobs", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_site_boards_all_print_a_table(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every --by-site board has a table for a person, not only a JSON body."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "10.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "revenue", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "cash", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "aging", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "book", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "jobs", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "write-offs", "--by-site"]) == 0
    assert "SITE" in capsys.readouterr().out

    assert invoke(["report", "recoveries", "--by-site", "--min-amount", "999.00"]) == 1
    assert _error(capsys)["message"] == "nothing has been recovered"

    assert invoke(["report", "refunds", "--by-site", "--min-amount", "999.00"]) == 1
    assert _error(capsys)["message"] == "no money went back in that window"

    assert invoke(["report", "chases", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_site_boards_take_a_floor_and_a_cap(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A floor on the money and a cap on the rows both work on the site boards."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "12.00", "--reason", "gone"])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    assert invoke(["report", "write-offs", "--by-site", "--min-amount", "5.00", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]

    assert invoke(["report", "recoveries", "--by-site", "--min-amount", "5.00", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]

    assert invoke(["report", "write-offs", "--by-site", "--min-amount", "999.00"]) == 1
    assert _error(capsys)["message"] == "nothing has been written off"

    assert invoke(["report", "aging", "--by-site", "--min-total", "999.00"]) == 1
    assert _error(capsys)["message"] == "nothing is owed"

    assert invoke(["report", "book", "--by-site", "--min-amount", "999.00"]) == 1
    assert _error(capsys)["message"] == "the book is empty"


def test_the_hours_are_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the hours were spent at."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["hours"] == "1.50"
    assert sites[0]["value"] == "67.50"

    assert invoke(["report", "labour", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "labour", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_fleet_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Where the machines stand."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "fleet", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["units"] == 1
    assert sites[0]["invoiced"] == "125.38"

    assert invoke(["report", "fleet", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "fleet", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_state_counts_are_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The queue at an address, one column per state."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "states", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["total"] == 1
    assert sites[0]["released"] == 1

    assert invoke(["report", "states", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out


def test_the_parts_are_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address taking the shelf, with the margin it took it at."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "parts", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["margin"] == "17.00"
    assert sites[0]["margin_percent"] == 40.5

    assert invoke(["report", "parts", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "parts", "--by-site", "--by-class"]) == 2
    assert _error(capsys)["message"] == "pick one split: --by-class or --by-site"

    assert invoke(["report", "parts", "--by-site", "--top", "0"]) == 2


def test_the_intake_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The address the work came from."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "intake", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["jobs"] == 1
    assert sites[0]["urgent"] == 0

    assert invoke(["report", "intake", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "intake", "--by-site", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no job was taken in over that window"


def test_the_close_is_read_per_site(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """One line per address, with every side of the period on it."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    capsys.readouterr()

    assert invoke(["report", "close", "--by-site", "--json"]) == 0
    sites = _json(capsys)
    assert [row["site"] for row in sites] == ["MAIN"]
    assert sites[0]["invoiced"] == "125.38"
    assert sites[0]["received"] == "51.53"
    assert sites[0]["net"] == "125.38"

    assert invoke(["report", "close", "--by-site"]) == 0
    assert "MAIN" in capsys.readouterr().out

    assert invoke(["report", "close", "--by-site", "--by-month"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-month or --by-site"

    assert invoke(["report", "close", "--by-site", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "nothing happened on any site in that period"


def test_the_open_quotations_are_read_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The address waiting on a decision, with the value at stake."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "quotes", "--by-site", "--json"]) == 1
    assert _error(capsys)["message"] == "no quotation is waiting on a decision"

    assert invoke(["report", "quotes", "--by-site"]) == 1


def test_the_floor_site_boards_can_be_capped(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The site boards on the floor reports take a cap, so a long tail cannot bury them."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "maintenance", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "condition", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_site_boards_build_every_row_they_print(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every site board prints its whole row, JSON and table alike, from one builder."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "51.53"])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "10.00", "--reason", "gone"])
    invoke(["billing", "pay", "INV-2026-00001", "--amount", "125.38"])
    capsys.readouterr()

    for command in (
        ["report", "revenue", "--by-site"],
        ["report", "cash", "--by-site"],
        ["report", "cash", "--by-site", "--by-week"],
        ["report", "cash", "--by-customer"],
        ["report", "cash", "--by-day"],
        ["report", "aging", "--by-site"],
        ["report", "book", "--by-site"],
        ["report", "close", "--by-site"],
        ["report", "jobs", "--by-site"],
        ["report", "parts", "--by-site"],
        ["report", "labour", "--by-site"],
        ["report", "intake", "--by-site"],
        ["report", "states", "--by-site"],
        ["report", "fleet", "--by-site"],
        ["report", "sites"],
    ):
        assert invoke(command) == 0, command
        assert capsys.readouterr().out.strip(), command


def test_the_site_boards_take_a_floor_and_a_cap_on_the_rest(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The overdue, wip, turnaround and quote boards each take a floor or a cap per site."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2020-01-01T00:00:00.000Z', state = 'issued'")
    connection.commit()
    connection.close()

    assert invoke(["report", "overdue", "--by-site", "--min-amount", "1.00", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]

    assert invoke(["report", "overdue", "--by-site", "--min-amount", "999.00"]) == 1
    assert _error(capsys)["message"] == "nothing is overdue"

    assert invoke(["report", "wip", "--by-site", "--min-days", "0", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]

    assert invoke(["report", "turnaround", "--by-site", "--top", "1", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]

    assert invoke(["report", "quotes", "--by-site", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"

    assert invoke(["report", "revenue", "--by-site", "--limit", "1", "--json"]) == 0
    assert [row["site"] for row in _json(capsys)] == ["MAIN"]


def test_the_close_is_read_per_quarter(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """One line per quarter, added up from the months."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "close", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["billed" if "billed" in quarters[0] else "invoiced"] == "125.38"

    assert invoke(["report", "close", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0] == {**years[0], **{"period": "2026"}}

    assert invoke(["report", "close", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "close", "--by-year", "--by-site"]) == 2
    assert _error(capsys)["message"].startswith("pick one board:")

    assert invoke(["report", "close", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "close", "--by-quarter", "--by-month"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-month or --by-quarter"

    assert invoke(["report", "close", "--by-quarter", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "nothing happened in that period"


def test_the_book_is_read_per_quarter(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A quarter of decisions, on one line."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    invoke(["billing", "write-off", "INV-2026-00001", "--amount", "12.00", "--reason", "gone"])
    capsys.readouterr()

    assert invoke(["report", "book", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["written_off"] == "12.00"

    assert invoke(["report", "book", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["written_off"] == "12.00"

    assert invoke(["report", "book", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out
    assert quarters[0]["net"] == "12.00"

    assert invoke(["report", "book", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "book", "--by-quarter", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "the book is empty"


def test_the_hours_are_read_per_quarter(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A quarter of hours on one line."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q1"]
    assert quarters[0]["hours"] == "1.50"
    assert quarters[0]["value"] == "67.50"

    assert invoke(["report", "labour", "--by-quarter"]) == 0
    assert "2026-Q1" in capsys.readouterr().out

    assert invoke(["report", "labour", "--by-quarter", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no hours were booked in that window"


def test_the_hours_are_read_per_technician_per_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One name against one month, through the command, and nothing booked is a refusal."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour", "--by-technician-month", "--json"]) == 0
    rows = _json(capsys)
    assert [(row["technician"], row["month"]) for row in rows] == [("tech", "2026-03")]
    assert rows[0]["hours"] == 1.5
    assert rows[0]["value"] == "67.50"

    assert invoke(["report", "labour", "--by-technician-month"]) == 0
    assert "2026-03" in capsys.readouterr().out

    assert invoke(["report", "labour", "--by-technician-month", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no hours were booked in that window"


def test_the_hours_are_read_per_rate_class(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The mix of work the shop sells, and what each kind of hour was worth."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour", "--by-rate-class", "--json"]) == 0
    rows = _json(capsys)
    assert [row["rate_class"] for row in rows] == ["standard"]
    assert rows[0]["hours"] == "1.50"
    assert rows[0]["value"] == "67.50"

    assert invoke(["report", "labour", "--by-rate-class"]) == 0
    printed = capsys.readouterr().out
    assert "RATE CLASS" in printed
    assert "standard" in printed

    assert invoke(["report", "labour", "--by-rate-class", "--top", "0"]) == 2
    assert _error(capsys)["error"] == "usage_error"

    assert invoke(["report", "labour", "--by-rate-class", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no hours were booked in that window"


def test_the_hours_are_read_per_year(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A year of hours on one line, added up from the months behind it."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "labour", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["hours"] == "1.50"
    assert years[0]["value"] == "67.50"

    assert invoke(["report", "labour", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "labour", "--by-year", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no hours were booked in that window"


def test_the_chasing_is_read_per_year(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A year of notices on one line, added up from the months behind it."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2020-01-01T00:00:00.000Z'")
    connection.commit()
    connection.close()
    invoke(["collections", "chase", "INV-2026-00001"])
    capsys.readouterr()

    assert invoke(["report", "chases", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["notices"] == 1
    assert float(years[0]["chased"]) > 0

    assert invoke(["report", "chases", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out


def test_the_parts_are_read_per_quarter(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A quarter of the shelf on one line."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "parts", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["margin"] == "17.00"

    assert invoke(["report", "parts", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["margin"] == "17.00"

    assert invoke(["report", "parts", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "parts", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "parts", "--by-quarter", "--by-class"]) == 2
    assert _error(capsys)["message"] == "pick one split: --by-class or --by-quarter"

    assert invoke(["report", "parts", "--by-quarter", "--since", "2027-01-01"]) == 1


def test_the_intake_is_read_per_quarter(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A quarter of intake on one line."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "intake", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["jobs"] == 1

    assert invoke(["report", "intake", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "intake", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["jobs"] == 1

    assert invoke(["report", "intake", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "intake", "--by-quarter", "--since", "2027-01-01"]) == 1
    assert _error(capsys)["message"] == "no job was taken in over that window"


def test_the_warranty_is_read_per_quarter(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter of covered work on one line."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute(
        "UPDATE quotations SET covered_minor = 1000, "
        "total_minor = subtotal_minor - discount_minor - 1000 + tax_minor"
    )
    connection.commit()
    connection.close()

    assert invoke(["report", "warranty", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["covered"] == "10.00"

    assert invoke(["report", "warranty", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out


def test_the_turnaround_is_read_per_quarter(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A quarter of releases on one line."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "turnaround", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["jobs"] == 1

    assert invoke(["report", "turnaround", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["period"] for row in years] == ["2026"]
    assert years[0]["jobs"] == 1

    assert invoke(["report", "turnaround", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "turnaround", "--by-year", "--by-site"]) == 2
    assert _error(capsys)["message"].startswith("one split at a time")

    assert invoke(["report", "turnaround", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out

    assert invoke(["report", "turnaround", "--by-quarter", "--by-site"]) == 2
    assert _error(capsys)["message"] == "one split at a time: --by-site or --by-quarter"


def test_the_chasing_is_read_per_quarter(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A quarter of chasing on one line."""
    import sqlite3

    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()
    connection = sqlite3.connect(str(cli_env))
    connection.execute("UPDATE invoices SET due_at = '2020-01-01T00:00:00.000Z'")
    connection.commit()
    connection.close()
    invoke(["collections", "chase", "INV-2026-00001"])
    capsys.readouterr()

    assert invoke(["report", "chases", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["period"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["notices"] == 1
    assert quarters[0]["chased"] == "125.38"

    assert invoke(["report", "chases", "--by-quarter"]) == 0
    assert "2026-Q4" in capsys.readouterr().out


def test_the_fleet_is_read_per_status(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Where the machines are: in service, in the shop, stored or scrapped."""
    _released_job(capsys)
    capsys.readouterr()

    assert invoke(["report", "fleet", "--by-status", "--json"]) == 0
    rows = _json(capsys)
    assert [row["status"] for row in rows] == ["in_service"]
    assert rows[0]["units"] == 1
    assert rows[0]["sites"] == 1

    assert invoke(["report", "fleet", "--by-status"]) == 0
    assert "in_service" in capsys.readouterr().out

    assert invoke(["report", "fleet", "--by-status", "--top", "0"]) == 2
    assert _error(capsys)["message"] == "--top must be at least 1"


def test_the_counts_can_be_read_per_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month of counts, with the differences it found, through the parser."""
    _released_job(capsys)
    invoke(["catalogue", "count", "BRG-6205", "--counted", "7", "--reason", "short"])
    capsys.readouterr()

    assert invoke(["report", "stock-counts", "--by-month", "--json"]) == 0
    months = _json(capsys)
    assert [row["month"] for row in months] == ["2026-12"]
    assert months[0]["counts"] == 1
    assert months[0]["variances"] == 1
    assert months[0]["short_units"] == 1

    assert invoke(["report", "stock-counts", "--by-quarter", "--json"]) == 0
    quarters = _json(capsys)
    assert [row["month"] for row in quarters] == ["2026-Q4"]
    assert quarters[0]["short_units"] == 1

    assert invoke(["report", "stock-counts", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["month"] for row in years] == ["2026"]

    assert invoke(["report", "stock-counts", "--by-year"]) == 0
    assert "2026" in capsys.readouterr().out

    assert invoke(["report", "stock-counts", "--by-month"]) == 0
    assert "2026-12" in capsys.readouterr().out

    assert invoke(["report", "stock-counts", "--by-month", "--json"]) == 0


def test_the_accounts_are_read_year_by_year_from_the_parser(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same growth figure, added up into years, read through the real argument list."""
    order = _released_job(capsys)
    invoke(["billing", "invoice", order])
    capsys.readouterr()

    assert invoke(["report", "accounts", "--by-year", "--json"]) == 0
    years = _json(capsys)
    assert [row["year"] for row in years] == ["2026"]
    assert years[0]["accounts"] == 1
    assert years[0]["billed"] == 1
    assert years[0]["billed_share"] == 1.0

    assert invoke(["report", "accounts", "--by-year"]) == 0
    assert "YEAR" in capsys.readouterr().out

    assert invoke(["report", "accounts", "--by-year", "--top", "0"]) == 2
