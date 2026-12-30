"""Cash by month: what the shop actually took, and what it gave back."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(database: Database, clock: FixedClock) -> ReportService:
    return ReportService(database, clock, "USD")


def _invoiced(shop: Workshop) -> str:
    return shop.billing.invoice(shop.released(), actor="ops").number


def test_a_month_with_no_movement_has_no_row(shop: Workshop, reports: ReportService) -> None:
    assert reports.cash_by_month() == []


def test_a_payment_is_cash_in_its_own_month(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(1200))
    rows = reports.cash_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    assert rows[0].receipts == 1
    assert rows[0].received == Money(1200)
    assert rows[0].refunds == 0
    assert rows[0].net == Money(1200)


def test_a_refund_is_shown_beside_the_cash_not_net_off(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(2000))
    shop.billing.refund(number, actor="ops", amount=Money(500), reason="returned the pump")
    rows = reports.cash_by_month()
    assert rows[0].receipts == 1
    assert rows[0].received == Money(2000)
    assert rows[0].refunds == 1
    assert rows[0].refunded == Money(500)
    assert rows[0].net == Money(1500)


def test_a_month_with_only_a_refund_still_appears(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(800))
    shop.billing.refund(number, actor="ops", amount=Money(800), reason="job redone")
    rows = reports.cash_by_month(since="2026-03-01", until="2026-04-01")
    assert len(rows) == 1
    assert rows[0].net == Money(0)


def test_two_months_are_two_rows_newest_first(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(700))
    shop.billing.pay(number, actor="ops", amount=Money(300))
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = '2026-02-11T09:00:00.000Z' WHERE amount_minor = 700"
    )
    rows = reports.cash_by_month()
    assert [row.month for row in rows] == ["2026-03", "2026-02"]
    assert rows[0].net == Money(300)
    assert rows[1].net == Money(700)


def test_the_window_is_half_open_so_two_windows_share_no_cash(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    march = reports.cash_by_month(since="2026-03-01", until="2026-04-01")
    april = reports.cash_by_month(since="2026-04-01", until="2026-05-01")
    assert [row.month for row in march] == ["2026-03"]
    assert april == []


def test_a_window_that_ends_before_the_money_moved_is_empty(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    assert reports.cash_by_month(until="2026-03-01") == []


def test_months_back_from_today_reaches_the_movement(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    assert [row.month for row in reports.cash_by_month(months=1)] == ["2026-03"]
    assert reports.cash_by_month(months=12, until="2026-01-01") == []


def test_a_window_shorter_than_a_month_is_refused(shop: Workshop, reports: ReportService) -> None:
    with pytest.raises(ValidationError):
        reports.cash_by_month(months=0)


def test_a_malformed_date_is_refused_before_any_query(
    shop: Workshop, reports: ReportService
) -> None:
    with pytest.raises(ValidationError):
        reports.cash_by_month(since="2026-3-1")


def test_the_window_totals_add_up_the_months(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(900))
    shop.billing.pay(number, actor="ops", amount=Money(300))
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = '2026-02-11T09:00:00.000Z' WHERE amount_minor = 900"
    )
    totals = reports.cash_totals()
    assert totals.months == 2
    assert totals.receipts == 2
    assert totals.received == Money(1200)
    assert totals.net == Money(1200)


def test_the_totals_put_the_refunds_beside_the_receipts(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(600))
    shop.billing.refund(number, actor="ops", amount=Money(200), reason="returned")
    totals = reports.cash_totals()
    assert totals.received == Money(600)
    assert totals.refunded == Money(200)
    assert totals.net == Money(400)


def test_an_empty_window_totals_to_nothing(shop: Workshop, reports: ReportService) -> None:
    totals = reports.cash_totals()
    assert totals.months == 0
    assert totals.net == Money(0)


def test_a_quarter_adds_up_three_months(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(500))
    shop.billing.pay(number, actor="ops", amount=Money(200))
    shop.billing.pay(number, actor="ops", amount=Money(100))
    for amount, when in ((500, "2026-01-05"), (200, "2026-02-05")):
        shop.database.execute(
            "UPDATE invoice_payments SET paid_at = ? WHERE amount_minor = ?",
            (f"{when}T09:00:00.000Z", amount),
        )
    quarters = reports.cash_by_quarter()
    assert [row.month for row in quarters] == ["2026-Q1"]
    assert quarters[0].receipts == 3
    assert quarters[0].received == Money(800)
    assert quarters[0].net == Money(800)


def test_two_quarters_come_newest_first(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    shop.billing.pay(number, actor="ops", amount=Money(300))
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = '2025-11-20T09:00:00.000Z' WHERE amount_minor = 400"
    )
    quarters = reports.cash_by_quarter()
    assert [row.month for row in quarters] == ["2026-Q1", "2025-Q4"]
    assert quarters[1].received == Money(400)
    assert quarters[0].received == Money(300)


def test_the_quarters_and_the_months_tell_the_same_story(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(700))
    shop.billing.refund(number, actor="ops", amount=Money(150), reason="returned")
    months = reports.cash_by_month()
    quarters = reports.cash_by_quarter()
    assert sum(row.net.minor for row in months) == sum(row.net.minor for row in quarters)
    assert sum(row.receipts for row in months) == sum(row.receipts for row in quarters)


def test_cash_can_be_split_by_the_account_it_came_from(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(650))
    rows = reports.cash_by_customer()
    assert [(row.month, row.customer_code) for row in rows] == [("2026-03", "ACME")]
    assert rows[0].received == Money(650)
    assert rows[0].net == Money(650)


def test_a_refund_is_named_on_the_account_it_went_back_to(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    shop.billing.refund(number, actor="ops", amount=Money(100), reason="returned")
    row = reports.cash_by_customer()[0]
    assert row.receipts == 1
    assert row.refunds == 1
    assert row.refunded == Money(100)
    assert row.net == Money(300)


def test_the_per_account_rows_add_up_to_the_monthly_totals(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(250))
    shop.billing.refund(number, actor="ops", amount=Money(50), reason="returned")
    per_customer = reports.cash_by_customer()
    totals = reports.cash_totals()
    assert sum(row.net.minor for row in per_customer) == totals.net.minor
    assert sum(row.received.minor for row in per_customer) == totals.received.minor


def test_the_per_account_cash_takes_a_window(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(300))
    assert reports.cash_by_customer(until="2026-03-01") == []


def test_the_till_is_counted_day_by_day(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(450))
    days = reports.cash_by_day()
    assert [row.day for row in days] == ["2026-03-04"]
    assert days[0].receipts == 1
    assert days[0].received == Money(450)
    assert days[0].net == Money(450)


def test_a_refund_shows_on_the_day_it_was_given_back(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(600))
    shop.billing.refund(number, actor="ops", amount=Money(200), reason="returned")
    day = reports.cash_by_day()[0]
    assert day.received == Money(600)
    assert day.refunded == Money(200)
    assert day.net == Money(400)


def test_two_days_are_two_rows_newest_first(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(100))
    shop.billing.pay(number, actor="ops", amount=Money(250))
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = '2026-03-02T09:00:00.000Z' WHERE amount_minor = 100"
    )
    days = reports.cash_by_day()
    assert [row.day for row in days] == ["2026-03-04", "2026-03-02"]
    assert days[1].received == Money(100)


def test_the_days_add_up_to_the_month(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(300))
    shop.billing.pay(number, actor="ops", amount=Money(200))
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = '2026-03-01T09:00:00.000Z' WHERE amount_minor = 300"
    )
    days = reports.cash_by_day()
    months = reports.cash_by_month()
    assert sum(row.net.minor for row in days) == months[0].net.minor
    assert len(days) == 2


def test_a_day_window_cuts_the_days_it_leaves_out(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(300))
    assert reports.cash_by_day(until="2000-01-01") == []
    assert reports.cash_by_day(since="2000-01-01") != []


def test_cash_can_be_read_week_by_week(shop: Workshop, reports: ReportService) -> None:
    """The till counted by the week, named by the Monday it starts on."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))

    weeks = reports.cash_by_week()
    assert [row.week for row in weeks] == ["2026-03-02"]
    assert weeks[0].receipts == 1
    assert weeks[0].received == Money(400)
    assert weeks[0].refunds == 0
    assert weeks[0].net == Money(400)


def test_a_refund_lands_in_its_own_week(shop: Workshop, reports: ReportService) -> None:
    """A refund in another week is another week's figure, not a correction of the first."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    shop.billing.refund(number, actor="ops", amount=Money(150), reason="returned")
    shop.database.execute("UPDATE invoice_refunds SET refunded_at = '2026-03-10T09:00:00.000Z'")

    weeks = reports.cash_by_week()
    assert [row.week for row in weeks] == ["2026-03-09", "2026-03-02"]
    assert weeks[0].refunded == Money(150)
    assert weeks[0].net == Money(-150)
    assert weeks[1].received == Money(400)


def test_the_weeks_and_the_months_tell_the_same_story(
    shop: Workshop, reports: ReportService
) -> None:
    """A month is its weeks added up, so the two views cannot disagree about the cash."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(700))
    shop.billing.refund(number, actor="ops", amount=Money(120), reason="returned")

    months = reports.cash_by_month()
    weeks = reports.cash_by_week()
    assert sum(row.received.minor for row in months) == sum(row.received.minor for row in weeks)
    assert sum(row.refunded.minor for row in months) == sum(row.refunded.minor for row in weeks)
    assert sum(row.net.minor for row in months) == sum(row.net.minor for row in weeks)


def test_a_week_window_must_be_at_least_one_month(shop: Workshop, reports: ReportService) -> None:
    """A window of zero months would silently report the whole book, so it is refused."""
    with pytest.raises(ValidationError) as raised:
        reports.cash_by_week(months=0)
    assert raised.value.context["months"] == 0


def test_refunds_can_be_added_up_into_quarters(shop: Workshop, reports: ReportService) -> None:
    """A quarter of money going back, which is the figure a board asks about."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    shop.billing.refund(number, actor="ops", amount=Money(150), reason="returned")

    quarters = reports.refunds_by_quarter()
    assert [row.month for row in quarters] == ["2026-Q1"]
    assert quarters[0].refunds == 1
    assert quarters[0].refunded == Money(150)


def test_the_refund_quarters_and_months_agree(shop: Workshop, reports: ReportService) -> None:
    """A quarter is its months added up, so the two views cannot disagree about the money."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))
    shop.billing.refund(number, actor="ops", amount=Money(120), reason="returned")

    months = reports.refunds_by_month()
    quarters = reports.refunds_by_quarter()
    assert sum(row.refunded.minor for row in months) == sum(row.refunded.minor for row in quarters)
    assert sum(row.refunds for row in months) == sum(row.refunds for row in quarters)


def test_the_cash_can_be_read_per_account_per_week(shop: Workshop, reports: ReportService) -> None:
    """A big payer inside one week, which the month view averages away."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(400))

    weeks = reports.cash_by_customer(by_week=True)
    assert [(row.month, row.customer_code) for row in weeks] == [("2026-03-02", "ACME")]
    assert weeks[0].received == Money(400)
    assert weeks[0].net == Money(400)

    months = reports.cash_by_customer()
    assert sum(row.received.minor for row in months) == sum(row.received.minor for row in weeks)


def test_the_cash_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """The address the money came from, on the same figures the account view prints."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(5153))

    rows = reports.cash_by_site()
    assert [row.site_code for row in rows] == ["MAIN"]
    assert rows[0].site_name == "Main"
    assert rows[0].receipts == 1
    assert rows[0].received == Money(5153)
    assert rows[0].refunds == 0
    assert rows[0].net == Money(5153)


def test_the_refunds_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address keeps being refunded, not just which account."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(5153))
    shop.billing.refund(number, actor="ops", amount=Money(1000), reason="overcharged")

    rows = reports.refunds_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].refunds == 1
    assert rows[0].refunded == Money(1000)
    assert rows[0].last_refunded_at.startswith("2026-03")
