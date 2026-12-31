"""Month-end figures survive corrections through the command line."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.cli.money_desk import Desk


@pytest.fixture
def desk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Desk:
    return Desk(tmp_path, monkeypatch, capsys)


def test_credit_and_void_after_the_march_close(desk: Desk) -> None:
    _, first = desk.bill(1000)
    _, second = desk.bill(500, "BETA")
    march = "--since 2026-03-01 --until 2026-04-01"
    queries = [
        "report close",
        "report close --by-site",
        "report close --by-customer",
        "report revenue",
        "report revenue --by-site",
        "report book",
        "report book --by-site",
        "report book --by-customer",
        "billing invoices",
        "customer statement ACME",
        "customer statement BETA",
    ]
    before = [desk.run(f"{query} {march}") for query in queries]
    assert before[0]["invoiced"] == "1500.00"
    rows = desk.export(f"invoices {march}")
    assert len(rows) == 2
    desk.at("2026-04-02")
    desk.run("billing close-month 2026-03")
    desk.run(f"billing credit {first} --amount 200 --reason price")
    voided = desk.run(f"billing void {second}")
    assert voided["outstanding"]["minor"] == 0
    assert before == [desk.run(f"{query} {march}") for query in queries]
    assert rows == desk.export(f"invoices {march}")
    assert desk.close("month") == {"2026-03": "1500.00", "2026-04": "-700.00"}
    assert desk.close("quarter") == {"2026-Q1": "1500.00", "2026-Q2": "-700.00"}
    assert desk.close("year") == {"2026": "800.00"}
    assert desk.run("report aging --as-of 2026-03-31")[0]["outstanding"] == "1500.00"
    assert desk.run("report book --as-of 2026-04-02")["outstanding"] == "800.00"
    assert [r["invoiced"] for r in desk.export("revenue")] == ["1500.00", "-700.00"]
    assert [r["invoiced"] for r in desk.export("revenue-quarters")] == ["1500.00", "-700.00"]
    april = desk.statement("--since 2026-04-01")
    assert april["opening"]["minor"] == 100000
    assert april["invoiced"]["minor"] == -20000
    assert april["paid"]["minor"] == 0
    assert april["outstanding"]["minor"] == 80000
    other = desk.run("customer statement BETA --since 2026-04-01")
    assert other["opening"]["minor"] == 50000
    assert other["lines"][0]["kind"] == "void"
    assert other["invoiced"]["minor"] == -50000
    assert other["outstanding"]["minor"] == 0


def test_reissue_over_new_year_then_receive_an_earlier_payment(desk: Desk) -> None:
    desk.at("2025-12-01")
    order, old = desk.bill(160)
    desk.at("2026-01-10")
    desk.run("billing close-month 2025-12")
    desk.run(f"billing void {old}")
    issued = desk.run(f"billing invoice {order} --note spelling")
    assert issued["due_at"].startswith("2025-12-31")
    new = issued["number"]
    assert new != old
    assert desk.run("report morning")["overdue"] == "160.00"
    desk.at("2026-02-01")
    desk.run(f"billing credit {new} --amount 41 --reason return")
    assert desk.close("month") == {"2025-12": "160.00", "2026-01": "0.00", "2026-02": "-41.00"}
    assert desk.close("quarter") == {"2025-Q4": "160.00", "2026-Q1": "-41.00"}
    assert desk.close("year") == {"2025": "160.00", "2026": "-41.00"}
    assert [r["invoiced"] for r in desk.export("close-years")] == ["160.00", "-41.00"]
    january = desk.statement("--since 2026-01-01 --until 2026-02-01")
    assert january["opening"]["minor"] == january["outstanding"]["minor"] == 16000
    assert sorted(line["kind"] for line in january["lines"]) == ["invoice", "void"]
    desk.run(f"billing pay {new} --amount 10 --on 2026-01-20 --reference P1")
    assert desk.statement("--as-of 2026-01-19")["outstanding"]["minor"] == 16000
    assert desk.statement("--as-of 2026-01-20")["outstanding"]["minor"] == 15000
    assert desk.statement("--since 2026-02-01")["opening"]["minor"] == 15000
    assert desk.statement()["outstanding"]["minor"] == 10900
    assert desk.run("report cash")[0]["month"] == "2026-01"
    assert desk.run("report morning")["overdue"] == "109.00"


def test_tax_rate_and_labour_price_are_retained_on_reissue(desk: Desk) -> None:
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "1000")
    order, old = desk.bill(100, hours=10)
    desk.at("2026-04-02")
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "2000")
    desk.run("catalogue rate-set --class standard --hourly 130")
    desk.run(f"billing void {old}")
    bill = desk.run(f"billing invoice {order} --note spelling")
    assert (bill["subtotal"]["minor"], bill["tax"]["minor"]) == (100000, 10000)
    assert desk.close("month")["2026-04"] == "0.00"
    desk.run(f"billing credit {bill['number']} --amount 110 --reason quantity")
    assert desk.close("month") == {"2026-03": "1100.00", "2026-04": "-110.00"}
    monthly = desk.run("report revenue --by-month")
    assert [m["net_of_tax"] for m in monthly] == ["-100.00", "1000.00"]
    assert [r["net"] for r in desk.run("report tax --by-period")] == ["-10.00", "100.00"]
    assert desk.statement()["outstanding"]["minor"] == 99000
    assert desk.run("report tax --by-year")[0]["net"] == "90.00"


def test_credit_tax_belongs_to_the_credit_month(desk: Desk) -> None:
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "1000")
    _, bill = desk.bill(1000)
    desk.at("2026-04-30")
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "2000")
    desk.run(f"billing credit {bill} --amount 110 --reason price")
    assert desk.run("report tax --until 2026-04-01")["net"] == "100.00"
    assert desk.run("report tax --since 2026-04-01")["net"] == "-10.00"
    for board in ("--by-customer", "--by-site", "--by-period"):
        assert desk.run(f"report tax {board} --until 2026-04-01")[0]["net"] == "100.00"
        assert desk.run(f"report tax {board} --since 2026-04-01")[0]["net"] == "-10.00"


def test_two_losses_then_a_mixed_recovery(desk: Desk) -> None:
    _, number = desk.bill(100)
    loss = f"billing write-off {number} --reason loss"
    desk.run(f"{loss} --amount 30")
    desk.at("2026-04-02")
    desk.run(f"{loss} --amount 20")
    desk.at("2026-05-02")
    desk.run(f"billing pay {number} --amount 80")
    for day, amount in (("2026-03-31", 7000), ("2026-04-30", 5000), ("2026-05-02", 0)):
        assert desk.statement(f"--as-of {day}")["outstanding"]["minor"] == amount
        assert desk.run(f"report book --as-of {day}")["outstanding"] == f"{amount / 100:.2f}"
    whole = desk.statement()
    assert whole["given_up"]["minor"] == 5000
    assert whole["came_back"]["minor"] == 3000
    assert whole["paid"]["minor"] == 8000
    assert whole["write_offs"] == 2
    window = "--as-of 2026-03-31 --days 31"
    assert desk.run(f"report book {window}")["written_off"] == "30.00"
    assert desk.run(f"report book {window} --by-month")[0]["written_off"]["minor"] == 3000
    for group in ("--by-site", "--by-customer"):
        assert desk.run(f"report book {window} {group}")[0]["written_off"] == "30.00"
    assert desk.run("report cash")[0]["received"] == "80.00"
    assert desk.run("report write-offs --until 2026-04-01")[0]["outstanding"] == "70.00"
    assert (
        desk.run("report write-offs --by-customer --until 2026-04-01")[0]["written_off"] == "30.00"
    )
    assert desk.run("report book --by-site --until 2026-04-01")[0]["outstanding"] == "70.00"
    assert desk.run("report book --by-customer --as-of 2026-04-30")[0]["outstanding"] == "50.00"


def test_payment_preceding_the_reissue_belongs_to_the_original_paper(desk: Desk) -> None:
    order, first = desk.bill(100)
    desk.at("2026-04-02")
    desk.run(f"billing void {first}")
    preview = desk.run(f"billing invoice {order} --dry-run")
    assert preview["due_on"] == "2026-03-31"
    new = desk.run(f"billing invoice {order} --note spelling")["number"]
    pay = f"billing pay {new} --amount 10 --reference late"
    assert "predates" in desk.run(f"{pay} --on 2026-02-28", status=1)["message"]
    desk.run(f"{pay} --on 2026-03-25")
    assert desk.statement("--as-of 2026-03-24")["outstanding"]["minor"] == 10000
    march = desk.statement("--as-of 2026-03-31")
    assert march["outstanding"]["minor"] == 9000
    assert march["lines"][-1]["reference"] == first
    assert desk.run("billing invoices --until 2026-04-01")[0]["paid"]["minor"] == 1000
    for until in ("2026-04-01", "2026-05-01"):
        assert desk.run(f"report book --until {until}")["outstanding"] == "90.00"
        assert desk.export(f"book --until {until}")[0]["outstanding"] == "90.00"
    assert desk.run("report cash")[0]["received"] == "10.00"
    assert desk.run("report morning")["overdue"] == "90.00"
    assert desk.run("billing invoices --unpaid")[0]["number"] == new
    paper = f"billing pay {first} --amount 5 --on 2026-03-26 --reference late-2"
    desk.run(paper + " --dry-run")
    assert desk.run(paper)["number"] == new
    assert "already" in desk.run(paper, status=1)["message"]
    assert desk.statement("--as-of 2026-03-31")["outstanding"]["minor"] == 8500
    assert desk.run("report book")["outstanding"] == "85.00"


def test_late_cash_does_not_recover_a_loss_before_it_exists(desk: Desk) -> None:
    _, bill = desk.bill(100)
    desk.at("2026-04-02")
    desk.run(f"billing write-off {bill} --reason gone")
    desk.at("2026-05-02")
    desk.run(f"billing pay {bill} --on 2026-03-25 --amount 10")
    march = desk.run("report book --until 2026-04-01")
    assert (march["outstanding"], march["recovered"]) == ("90.00", "0.00")
    april = desk.statement("--since 2026-04-01")
    assert (april["opening"]["minor"], april["paid"]["minor"]) == (9000, 0)
    assert (april["given_up"]["minor"], april["came_back"]["minor"]) == (10000, 1000)
    assert april["outstanding"]["minor"] == 0
    assert desk.run("report cash")[0]["month"] == "2026-03"
    assert desk.run("report recoveries --by-month")[0]["month"] == "2026-04"


def test_quote_revision_and_decision_leave_the_pricing_month_intact(desk: Desk) -> None:
    desk.at("2026-03-25")
    order = desk.job(100)
    desk.run(f"billing labour {order} --technician tech --class standard --hours 1 --on 2026-03-25")
    desk.run(f"billing quote {order} --discount 10")
    march = "report quotes --by-month --until 2026-04-01"
    before = desk.run(march)
    assert (before[0]["quoted"], before[0]["won"]) == ("90.00", "0.00")
    desk.at("2026-04-02")
    desk.run("billing close-month 2026-03")
    desk.run(f"billing quote {order} --discount 20")
    desk.run(f"billing accept {order}")
    assert desk.run(march) == before
    april = desk.run("report quotes --by-month")[0]
    assert (april["quoted"], april["won"]) == ("-10.00", "80.00")
    assert [r["total"] for r in desk.export("quote-months")] == ["-10.00", "90.00"]
    for state in ("in_progress", "inspection", "released"):
        desk.run(f"work-order move {order} --to {state}")
    bill = desk.run(f"billing invoice {order}")
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "2000")
    desk.run("catalogue rate-set --class standard --hourly 130")
    desk.run(f"billing void {bill['number']}")
    assert desk.run(f"billing invoice {order} --note spelling")["total"]["minor"] == 8000


def test_warranty_and_discount_cross_shop_midnight(desk: Desk) -> None:
    desk.patch.setenv("COGWRIGHT_TZ", "Africa/Cairo")
    desk.at("2026-03-31T22:00")
    order = desk.job(100, warranty=48)
    desk.run(f"billing labour {order} --technician tech --class standard --hours 1 --on 2026-04-01")
    quote = desk.run(f"billing quote {order} --discount 10")
    assert quote["covered"]["minor"] == 9000
    assert desk.export("warranty")[0]["month"] == "2026-04"
    assert desk.run("report warranty")[0]["month"] == "2026-04"
    desk.at("2026-05-01")
    desk.run("catalogue rate-set --class standard --hourly 130")
    desk.patch.setenv("COGWRIGHT_TAX_RATE_BP", "2000")
    desk.run(f"billing accept {order}")
    for state in ("in_progress", "inspection", "released"):
        desk.run(f"work-order move {order} --to {state}")
    assert desk.run(f"billing invoice {order}")["total"]["minor"] == 0
    assert desk.export("warranty")[0]["covered"] == "90.00"
