"""Posting rules, retained prices, cash isolation and local-day cutoffs."""

from __future__ import annotations

from datetime import date, timezone
from pathlib import Path

import pytest
from tests.cli.money_desk import Desk

from cogwright.specs.clock import start_of_day, start_of_next_day


@pytest.fixture
def desk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Desk:
    return Desk(tmp_path, monkeypatch, capsys)


def test_refund_is_spent_once_and_keeps_the_other_partial_payment(desk: Desk) -> None:
    order, bill = desk.bill(100)
    pay = f"billing pay {bill}"
    refund = f"billing refund {bill} --reason return"
    desk.run(f"{pay} --amount 15 --reference A")
    desk.run(f"{refund} --amount 15")
    assert "larger" in desk.run(f"{refund} --amount 15", status=1)["message"]
    for amount, owed in [(40, 6000), (30, 3000)]:
        result = desk.run(f"{pay} --amount {amount}")
        assert result["outstanding"]["minor"] == owed
        assert desk.statement()["lines"][-1]["balance"]["minor"] == owed
    desk.at("2026-04-01")
    desk.run(f"{refund} --amount 40")
    assert desk.statement()["outstanding"]["minor"] == 7000
    assert desk.run(f"billing void {bill}", status=1)["error"] == "rule_violation"
    assert [r["net"] for r in desk.run("report cash")] == ["-40.00", "70.00"]
    march = desk.run("report revenue --until 2026-04-01")[0]
    assert (march["paid"], march["outstanding"]) == ("70.00", "30.00")
    desk.run(f"{refund} --amount 30")
    desk.run(f"billing void {bill}")
    replacement = desk.run(f"billing invoice {order}")
    assert replacement["paid"]["minor"] == 0
    replay = f"billing pay {replacement['number']} --amount 15 --reference A"
    assert "already" in desk.run(replay, status=1)["message"]
    assert desk.statement()["outstanding"]["minor"] == 10000


def test_closed_and_future_days_refuse_cash_without_blocking_today(desk: Desk) -> None:
    _, bill = desk.bill(100)
    desk.at("2026-04-03")
    desk.run("billing close-month 2026-03")
    for command in (f"billing pay {bill}", "billing receipt ACME"):
        for day, word in (("2026-03-15", "closed"), ("2026-04-04", "future")):
            result = desk.run(f"{command} --amount 10 --on {day} --reference A", status=1)
            assert word in result["message"]
    desk.run(f"billing credit {bill} --amount 10 --reason error")
    desk.run("billing receipt ACME --amount 20 --on 2026-04-02 --reference A")
    assert desk.statement()["outstanding"]["minor"] == 7000
    desk.run("billing close-month 2026-04")
    for command in [
        f"pay {bill} --amount 1",
        f"refund {bill} --amount 1 --reason error",
        f"write-off {bill} --reason loss",
        f"credit {bill} --amount 1 --reason error",
        f"terms {bill} --days 20",
    ]:
        assert "closed" in desk.run(f"billing {command}", status=1)["message"]
    assert desk.statement()["outstanding"]["minor"] == 7000


def test_shop_midnight_and_both_cairo_clock_changes_survive_restore(desk: Desk) -> None:
    desk.patch.setenv("COGWRIGHT_TZ", "Africa/Cairo")
    _, number = desk.bill(100)
    desk.at("2026-03-31T22:00")
    desk.run(f"billing pay {number} --amount 1")
    assert desk.statement("--as-of 2026-03-31")["outstanding"]["minor"] == 10000
    assert desk.run("report book --until 2026-04-01")["outstanding"] == "100.00"
    assert desk.run("report close --until 2026-04-01")["received"] == "0.00"
    assert desk.run("report close --since 2026-04-01")["received"] == "1.00"
    for stamp, hours in (("2026-04-24T20:30", 23), ("2026-10-29T21:30", 25)):
        day = date.fromisoformat(stamp[:10])
        start = start_of_day(day, "Africa/Cairo").astimezone(timezone.utc)
        end = start_of_next_day(day, "Africa/Cairo").astimezone(timezone.utc)
        assert (end - start).total_seconds() == hours * 3600
        desk.at(stamp)
        command = f"billing pay {number} --amount 15 --reference P-{day}"
        desk.run(command)
        assert "already" in desk.run(command, status=1)["message"]
    assert [r["day"] for r in desk.run("report cash --by-day")] == [
        "2026-10-29",
        "2026-04-24",
        "2026-04-01",
    ]
    assert [r["received"] for r in desk.export("cash")] == ["16.00", "15.00"]
    assert desk.statement()["outstanding"]["minor"] == 6900
    before = desk.export("payments"), desk.statement(), desk.close("month")
    copy = str(desk.folder / "copy.db")
    desk.run("backup create --to", copy)
    desk.patch.setenv("COGWRIGHT_DB", str(desk.folder / "restored.db"))
    desk.run("backup restore --force --from", copy)
    assert before == (desk.export("payments"), desk.statement(), desk.close("month"))
    assert (
        "already"
        in desk.run("billing receipt ACME --amount 15 --reference P-2026-10-29", status=1)[
            "message"
        ]
    )


def test_overdue_and_changed_terms_have_their_own_history(desk: Desk) -> None:
    _, bill = desk.bill(100)
    desk.at("2026-05-01")
    desk.run(f"billing credit {bill} --amount 10 --reason adjustment")
    assert desk.run("report morning")["overdue"] == "90.00"
    desk.at("2026-05-02")
    assert desk.run("report morning")["overdue"] == "90.00"
    desk.run(f"billing terms {bill} --days 100")
    assert desk.run("report morning")["overdue"] == "0.00"
    for group in ("", "--by-site", "--by-customer"):
        assert desk.run(f"report overdue --as-of 2026-04-30 {group}")[0]["due"] == "100.00"
    assert desk.run("report aging --as-of 2026-05-01 --by-customer")[0]["31-60"] == "90.00"
    desk.at("2026-05-03")
    desk.run(f"billing pay {bill} --amount 90")
    assert desk.run("report aging --as-of 2026-05-02 --by-site")[0]["total"] == "90.00"


def test_two_sites_with_the_same_code_and_several_cash_months(desk: Desk) -> None:
    _, first = desk.bill(100)
    _, second = desk.bill(500, "BETA")
    desk.run(f"billing pay {first} --amount 20")
    desk.run(f"billing pay {second} --amount 50")
    desk.at("2026-04-02")
    desk.run(f"billing pay {first} --amount 10")
    desk.run(f"billing refund {second} --amount 5 --reason error")
    for group in ("site", "customer"):
        rows = desk.run(f"report close --by-{group}")
        assert {r["customer"]: (r["received"], r["refunded"]) for r in rows} == {
            "ACME": ("30.00", "0.00"),
            "BETA": ("50.00", "5.00"),
        }
    assert [r["number"] for r in desk.run("billing invoices --customer ACME")] == [first]
    assert desk.statement()["outstanding"]["minor"] == 7000
    assert [r["number"] for r in desk.run("customer reminder ACME")] == [first]


def test_returned_parts_and_hours_reverse_the_original_price_today(desk: Desk) -> None:
    order = desk.job(100)
    desk.run(
        "catalogue part-add --sku B1 --name Bearing --class bearing --stock 10 "
        "--cost 60 --price 100"
    )
    part = desk.run(f"billing part {order} --sku B1 --quantity 10")
    labour = f"billing labour {order} --technician tech --class standard --hours 1"
    hours = desk.run(f"{labour} --on 2026-03-01")
    desk.at("2026-04-02")
    desk.run("billing close-month 2026-03")
    assert "closed" in desk.run(f"{labour} --on 2026-03-31", status=1)["message"]
    desk.run("catalogue part-update B1 --cost 70 --price 130")
    desk.run("catalogue rate-set --class standard --hourly 130")
    remaining = desk.run(f"billing unfit {order} {part['id']} --quantity 1 --reason excess")
    assert remaining["amount"]["minor"] == 90000
    desk.run(f"billing unbook {order} {hours['id']} --reason excess")
    assert [r["value"] for r in desk.run("report labour --by-month")] == ["-100.00", "100.00"]
    assert [r["value"] for r in desk.export("labour-months")] == ["-100.00", "100.00"]
    parts = desk.run("report parts --by-month")
    assert [(r["revenue"], r["cost"]) for r in parts] == [
        ("-100.00", "-60.00"),
        ("1000.00", "600.00"),
    ]
    for board in ("", "--by-customer", "--by-site", "--by-month"):
        march = desk.run(f"report jobs {board} --until 2026-04-01")[0]
        april = desk.run(f"report jobs {board} --since 2026-04-01")[0]
        assert (march["labour"], march["parts"]) == ("100.00", "1000.00")
        assert (april["labour"], april["parts"]) == ("-100.00", "-100.00")
    assert desk.run("report parts --by-class --until 2026-04-01")[0]["revenue"] == "1000.00"
    assert "future" in desk.run(f"{labour} --on 2026-06-15", status=1)["message"]
    desk.run(f"{labour} --on 2026-04-02")
    desk.run(f"billing quote {order}")


def test_the_revenue_window_keeps_the_rest_of_the_account_balance(desk: Desk) -> None:
    _, bill = desk.bill(100)
    desk.bill(100)
    desk.at("2026-04-02")
    desk.run(f"billing credit {bill} --amount 20 --reason adjustment")
    for group in ("", "--by-site"):
        row = desk.run(f"report revenue {group} --since 2026-04-01")[0]
        assert (row["invoiced"], row["outstanding"]) == ("-20.00", "180.00")
    assert desk.run("report book")["outstanding"] == "180.00"
    assert desk.export("site-work")[0]["invoiced"] == "180.00"
    assert desk.export("site-money")[0]["outstanding"] == "180.00"


def test_printed_dates_use_the_same_midnight_as_the_cash_board(desk: Desk) -> None:
    desk.patch.setenv("COGWRIGHT_TZ", "Africa/Cairo")
    _, bill = desk.bill(100)
    desk.at("2026-03-31T22:00")
    desk.run(f"billing credit {bill} --amount 10 --reason wrong")
    desk.run(f"billing pay {bill} --amount 20")
    desk.run(f"billing refund {bill} --amount 5 --reason wrong")
    desk.run(f"billing write-off {bill} --reason gone")
    desk.run(f"billing pay {bill} --amount 5")
    for board in (
        "credits",
        "refunds",
        "refunds --by-site",
        "write-offs --by-site",
        "recoveries --by-site",
    ):
        assert "2026-04-01" in desk.text(f"report {board}")
    assert desk.run("report cash --by-day")[0]["net"] == "20.00"


@pytest.mark.parametrize(
    ("currency", "paid", "credit", "remaining"),
    [("BHD", "2.333", "1.100", "7.567"), ("JPY", "2", "1", "8")],
)
def test_exports_keep_the_currency_minor_unit(
    desk: Desk, currency: str, paid: str, credit: str, remaining: str
) -> None:
    desk.patch.setenv("COGWRIGHT_CURRENCY", currency)
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "1000")
    _, bill = desk.bill(10)
    desk.run(f"billing pay {bill} --amount {paid}")
    desk.at("2026-04-01")
    desk.run(f"billing credit {bill} --amount {credit} --reason excess")
    assert desk.run("report book")["outstanding"] == remaining
    assert desk.export("invoices")[0]["outstanding"] == remaining
    assert desk.export("book")[0]["outstanding"] == remaining
    assert desk.export("payments")[0]["amount"] == paid
    assert desk.export("cash")[0]["received"] == paid
    assert desk.export("revenue --since 2026-04-01")[0]["invoiced"] == "-" + credit
    assert desk.export("credit-notes")[0]["amount"] == credit
