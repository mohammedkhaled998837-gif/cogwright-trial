"""Two hand-priced corrections across two month closes, through the public desk."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.cli.money_desk import Desk

from cogwright.cli.main import invoke

NOV = "--since 2026-11-01 --until 2026-12-01"
DEC = "--since 2026-12-01 --until 2027-01-01"
LABOUR = "--technician ahmed --class standard"
JOB = "WO-2026-00001"
BILL = "INV-2026-00001"
REOPEN = f"work-order move {JOB} --to in_progress --reason hours"


@pytest.fixture
def desk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Desk:
    clerk = Desk(tmp_path, monkeypatch, capsys)
    clerk.at("2026-11-10T09:00")
    clerk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "1000")
    assert clerk.job(50) == JOB
    clerk.run(
        "catalogue part-add --sku BRG --name Bearing --class bearing "
        "--cost 40 --price 60 --stock 20"
    )
    return clerk


def _issue(desk: Desk, *, paid: bool = False) -> None:
    desk.run(f"billing labour {JOB} {LABOUR} --hours {3 if paid else 4} --on 2026-11-10")
    desk.run(f"billing part {JOB} --sku BRG --quantity {2 if paid else 1}")
    desk.run(f"billing quote {JOB}" + (" --discount 20" if paid else ""))
    desk.run(f"billing accept {JOB}")
    desk.run(f"work-order move {JOB} --to in_progress")
    _finish(desk, 27500 if paid else 28600)
    if paid:
        desk.run(f"billing pay {BILL} --amount 275")
    desk.at("2026-12-05T09:00")
    desk.run("billing close-month 2026-11")
    desk.run("catalogue rate-set --class standard --hourly 60")
    desk.run("catalogue part-update BRG --price 70 --cost 45")
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "1400")


def _finish(desk: Desk, expected: int) -> str:
    for state in ("inspection", "released"):
        desk.run(f"work-order move {JOB} --to {state}")
    assert desk.run(f"billing invoice {JOB} --dry-run")["total"]["minor"] == expected
    bill = desk.run(f"billing invoice {JOB}")
    assert bill["total"]["minor"] == expected
    return str(bill["number"])


def _history(desk: Desk, span: str) -> list[Any]:
    reports = [
        "report close",
        "report tax",
        "report revenue",
        "report jobs",
        "report quotes --by-month",
        "billing invoices",
        "customer statement ACME",
    ]
    return [desk.run(f"{command} {span}") for command in reports] + [
        desk.export(f"{board} {span}") for board in ("invoices", "job-margin", "labour-months")
    ]


def _clean(desk: Desk) -> None:
    doctor = desk.run("doctor")
    assert doctor["ok"] and doctor["audit"]["ok"]
    assert doctor["money"]["problems"] == []


def test_unpaid_down_then_up_after_two_closes(desk: Desk) -> None:
    _issue(desk)
    november = _history(desk, NOV)
    for number, hours, expected in [(BILL, 3, 23100), ("INV-2026-00002", 5, 34100)]:
        lines = desk.run(f"billing lines {JOB}")
        remove = f"billing unbook {JOB} {lines['labour'][0]['id']} --reason hours"
        assert f"billing void {number}" in desk.run(remove, status=1)["message"]
        desk.run(f"billing void {number}")
        assert "--reason" in desk.run(REOPEN.split(" --reason")[0], status=1)["message"]
        assert "work-order move" in desk.run(remove, status=1)["message"]
        desk.run(REOPEN)
        desk.run(remove)
        desk.run(f"billing unfit {JOB} {lines['parts'][0]['id']} --reason quantity")
        part = desk.run(f"billing part {JOB} --sku BRG --quantity 1 --on 2026-11-10")
        assert (part["unit_price"]["minor"], part["unit_cost"]["minor"]) == (6000, 4000)
        line = desk.run(f"billing labour {JOB} {LABOUR} --hours {hours} --on 2026-11-10")
        assert line["rate"]["minor"] == 5000
        assert line["recorded_at"].startswith("2026-12-05" if hours == 3 else "2027-01-05")
        desk.run(f"billing quote {JOB}")
        desk.run(f"billing accept {JOB}")
        _finish(desk, expected)
        assert _history(desk, NOV) == november
        assert desk.statement()["outstanding"]["minor"] == expected
        _clean(desk)
        if hours == 3:
            december = _history(desk, DEC)
            assert december[0]["invoiced"] == "-55.00"
            assert december[3][0]["margin"] == "-50.00"
            desk.at("2027-01-05T09:00")
            desk.run("billing close-month 2026-12")
    assert _history(desk, DEC) == december
    assert desk.close("month") == {"2026-11": "286.00", "2026-12": "-55.00", "2027-01": "110.00"}
    assert [r["value"] for r in desk.export("labour-months")] == ["100.00", "-50.00", "200.00"]


def test_paid_supplement_then_refund_and_credit_only_the_difference(desk: Desk) -> None:
    _issue(desk, paid=True)
    november = _history(desk, NOV)
    assert november[3][0]["margin"] == "170.00"  # 150 + 120 - 20 - 80
    extra = desk.run(
        f"billing supplement {BILL} --hours 2 --class standard --on 2026-11-10 --reason missed"
    )
    assert extra["supplement_to"] == BILL
    assert extra["work_order_id"] == november[5][0]["work_order_id"]
    assert extra["issued_at"].startswith("2026-12-05")
    assert (extra["subtotal"]["minor"], extra["tax"]["minor"]) == (10000, 1000)
    number = extra["number"]
    assert "billing pay" in desk.run(f"work-order move {JOB} --to closed", status=1)["message"]
    assert (
        "predates"
        in desk.run(f"billing pay {number} --amount 1 --on 2026-12-02", status=1)["message"]
    )
    desk.run(f"billing pay {number} --amount 110")
    assert desk.run("billing invoices")[0]["supplement_to"] == BILL
    desk.at("2027-01-05")
    desk.run("billing close-month 2026-12")
    # Only one extra hour was due. Return 55 of the 110 collected, then credit it.
    desk.run(f"billing refund {number} --amount 55 --reason hours")
    desk.run(f"billing credit {number} --amount 55 --reason hours")
    assert desk.statement()["outstanding"]["minor"] == 0
    assert desk.close("month") == {"2026-11": "275.00", "2026-12": "110.00", "2027-01": "-55.00"}
    assert desk.run("report jobs")[0]["margin"] == "220.00"
    target = f"billing supplement {BILL} --total 352 --reason difference"
    assert desk.run(target)["total"]["minor"] == 2200  # 352 - (275 + 110 - 55)
    assert "No extra" in desk.run(target, status=1)["message"]
    assert desk.statement()["outstanding"]["minor"] == 2200
    assert _history(desk, NOV) == november
    _clean(desk)


def test_discount_and_credit_change_margin_once_on_their_own_days(desk: Desk) -> None:
    _issue(desk, paid=True)
    credit = f"billing credit {BILL} --amount 55 --reason hours"
    lower = desk.run(f"billing supplement {BILL} --total 220 --reason hours", status=1)
    assert f"billing refund {BILL} --amount 55.00" in lower["message"]
    for option in ("", " --dry-run"):
        error = desk.run(credit + option, status=1)["message"]
        assert "refund first" in error and f"billing refund {BILL} --amount 55.00 --reason" in error
    desk.run(f"billing refund {BILL} --amount 55 --reason hours")
    assert desk.run("report jobs")[0]["margin"] == "170.00"
    desk.run(credit)
    for group in ("", "--by-site", "--by-customer", "--by-month"):
        for span, margin in ((NOV, "170.00"), (DEC, "-50.00")):
            assert desk.run(f"report jobs {group} {span}")[0]["margin"] == margin
    assert desk.export("job-margin")[0]["margin"] == "120.00"
    assert desk.run("report jobs --by-year")[0]["margin"] == "120.00"
    _clean(desk)


def test_release_revision_must_be_accepted_and_replaces_the_previous_one(desk: Desk) -> None:
    _issue(desk)
    desk.run(f"billing void {BILL}")
    quote = desk.run(f"billing quote {JOB} --discount 10")
    assert desk.run(f"report quotes {NOV}", status=1)["error"] == "no_result"
    for suffix in ["", " --dry-run"]:
        error = desk.run(f"billing invoice {JOB}{suffix}", status=1)
        assert f"billing accept {JOB}" in error["message"]
    desk.run(f"billing accept {JOB}")
    replacement = desk.run(f"billing invoice {JOB}")
    assert replacement["quotation_id"] == quote["id"]
    assert replacement["total"]["minor"] == 27500
    assert [q["state"] for q in desk.run(f"billing quotations {JOB}")] == ["superseded", "accepted"]
    assert desk.run("report morning")["quotes_waiting"] == 0
    _clean(desk)


def test_price_each_day_and_refuse_tomorrow(desk: Desk) -> None:
    _issue(desk)
    desk.run(f"billing void {BILL}")
    desk.run(REOPEN)
    assert (
        "future"
        in desk.run(f"billing labour {JOB} {LABOUR} --hours 1 --on 2026-12-06", status=1)["message"]
    )
    desk.run(f"billing labour {JOB} {LABOUR} --hours 1 --on 2026-11-10")
    desk.run(f"billing labour {JOB} {LABOUR} --hours 1 --on 2026-12-05")
    desk.run(f"billing part {JOB} --sku BRG --quantity 1")
    quote = desk.run(f"billing quote {JOB}")
    assert quote["total"]["minor"] == 48400  # (260 + 50 + 60 + 70) * 1.10
    desk.run(f"billing accept {JOB}")
    _finish(desk, 48400)


def test_close_separates_a_void_and_an_equal_reissue(desk: Desk) -> None:
    _issue(desk)
    desk.run(f"billing void {BILL}")
    desk.run(f"billing invoice {JOB}")
    result = desk.run(f"report close {DEC}")
    assert (result["bills"], result["issued"], result["voids"], result["voided"]) == (
        1,
        "286.00",
        1,
        "286.00",
    )
    assert result["invoiced"] == "0.00"
    text = " ".join(desk.text(f"report close {DEC}").split())
    assert "bills issued 1, 286.00" in text and "bills voided 1, 286.00" in text


def test_open_work_and_the_operator_calendar(desk: Desk) -> None:
    desk.at("2026-11-11T00:05")
    assert desk.export("wip-customers")[0]["oldest_days"] == "1"
    assert desk.run("report morning")["oldest_job_days"] == 1
    _issue(desk, paid=True)
    for group in ("", "--by-customer", "--by-site", "--by-technician"):
        assert desk.run(f"report wip {group}", status=1)["error"] == "no_result"
    for group in ("customers", "sites", "technicians"):
        assert invoke(["export", f"wip-{group}"]) == 1
        assert "no_result" in desk.output.readouterr().err
    assert desk.run("report morning")["open_jobs"] == 0
    assert (
        desk.run("report customers")[0]["open_jobs"]
        == desk.run("report sites")[0]["open_jobs"]
        == 0
    )
    assert desk.export("site-work")[0]["open_jobs"] == "0"


def test_supplement_limit_void_and_original_stay_independent(desk: Desk) -> None:
    _issue(desk, paid=True)
    command = f"billing supplement {BILL} --amount 55 --reason extra"
    desk.run("customer credit-limit ACME --amount 40")
    assert "credit limit" in desk.run(command, status=1)["message"]
    assert desk.statement()["outstanding"]["minor"] == 0
    desk.run("customer credit-limit ACME --none")
    extra = desk.run(command)
    assert extra["tax"]["minor"] == 500 and extra["subtotal"]["minor"] == 5000
    assert extra["number"] == "INV-2026-00002"
    reverse = f"billing void {extra['number']}"
    assert BILL in desk.text(f"{reverse} --dry-run")
    desk.run(f"billing refund {BILL} --amount 275 --reason full")
    for option in ("", " --dry-run"):
        assert extra["number"] in desk.run(f"billing void {BILL}{option}", status=1)["message"]
    desk.run(reverse)
    assert desk.run("report morning")["open_jobs"] == 0
    assert desk.run("report jobs")[0]["margin"] == "170.00"
    assert desk.statement()["outstanding"]["minor"] == 27500
    _clean(desk)


def test_late_edits_retire_a_stale_revision_and_commands_give_the_next_step(desk: Desk) -> None:
    _issue(desk)
    line = desk.run(f"billing lines {JOB}")["labour"][0]["id"]
    assert line in desk.text(f"billing lines {JOB}")
    usage = desk.run(f"billing unbook {line} --reason hours", status=2)
    assert "cogwright billing unbook <job> <line-id>" in usage["message"]
    early = desk.run(f"billing pay {BILL} --amount 1 --on 2026-11-28", status=1)
    assert "closed" in early["message"] and "cogwright billing pay" in early["message"]
    desk.run(f"billing void {BILL}")
    desk.run(REOPEN)
    desk.run(f"billing quote {JOB}")
    desk.run(f"billing accept {JOB}")
    desk.run(f"billing unbook {JOB} {line} --reason hours")
    desk.run(f"work-order move {JOB} --to inspection")
    desk.run(f"work-order move {JOB} --to released")
    refused = desk.run(f"billing invoice {JOB}", status=1)
    assert f"billing quote {JOB}" in refused["message"]
    desk.run(f"billing quote {JOB}")
    desk.run(f"billing accept {JOB}")
    assert desk.run(f"billing invoice {JOB}")["total"]["minor"] == 6600
    _clean(desk)


def test_partial_payment_credit_only_refunds_the_excess(desk: Desk) -> None:
    _issue(desk)
    desk.run(f"billing pay {BILL} --amount 250")
    # 36 is still owed on 286. A 55 reduction returns only 19 in cash.
    credit = f"billing credit {BILL} --amount 55 --reason hours"
    error = desk.run(credit, status=1)["message"]
    assert f"billing refund {BILL} --amount 19.00" in error
    desk.run(f"billing refund {BILL} --amount 19 --reason hours")
    desk.run(credit)
    assert desk.statement()["outstanding"]["minor"] == 0
    _clean(desk)


def test_retained_prices_across_multiple_catalogue_revisions(desk: Desk) -> None:
    _issue(desk)
    desk.at("2026-12-06")
    desk.run("catalogue part-update BRG --price 65 --cost 41")
    desk.run("catalogue raise-prices --percent 10")
    desk.run("catalogue rate-set --class standard --hourly 52")
    desk.at("2026-12-08")
    desk.run("catalogue rate-set --class standard --hourly 68")
    desk.run("catalogue part-update BRG --price 90 --cost 51")
    desk.run(f"billing void {BILL}")
    desk.run(REOPEN)
    part = desk.run(f"billing part {JOB} --sku BRG --quantity 1 --on 2026-12-07")
    assert (part["unit_price"]["minor"], part["unit_cost"]["minor"]) == (7150, 4100)
    line = desk.run(f"billing labour {JOB} {LABOUR} --hours 1 --on 2026-12-07")
    assert line["rate"]["minor"] == 5200
