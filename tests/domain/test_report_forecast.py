"""The cash forecast: what is due to arrive, and in which week."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock, day_of, from_iso, to_iso
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(database: Database, clock: FixedClock) -> ReportService:
    return ReportService(database, clock, "USD")


def test_a_bill_falls_into_the_week_it_is_due(shop: Workshop, reports: ReportService) -> None:
    """The forecast is dated by the due date, so a bill issued today is counted ahead."""
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    rows = reports.forecast(weeks=8)

    assert rows, "a bill was just issued and nothing is forecast"
    assert sum(row.invoices for row in rows) == 1
    assert sum(row.due.minor for row in rows) == invoice.outstanding.minor


def test_a_settled_bill_drops_out_of_the_forecast(shop: Workshop, reports: ReportService) -> None:
    """Money already in is not still to come, so paying the bill empties the week."""
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.outstanding)

    assert reports.forecast(weeks=8) == []


def test_the_two_readings_of_one_forecast_agree(shop: Workshop, reports: ReportService) -> None:
    """The week view and the account view count the same bills, so their totals match."""
    shop.billing.invoice(shop.released(), actor="ops")

    weeks = reports.forecast(weeks=8)
    accounts = reports.forecast_by_customer(weeks=8)

    assert sum(row.due.minor for row in weeks) == sum(row.due.minor for row in accounts)
    assert accounts[0].customer_code == "ACME"
    assert accounts[0].invoices == 1


def test_a_draft_bill_is_not_forecast_as_money() -> None:
    """A draft is not a bill the account has been given, so it cannot be money to come."""
    from cogwright.store.reports_receivables import (
        _FORECAST_BY_CUSTOMER_SQL,
        _FORECAST_SQL,
    )

    for sql in (_FORECAST_SQL, _FORECAST_BY_CUSTOMER_SQL):
        assert "'draft'" in sql


def test_a_window_of_no_weeks_is_refused(shop: Workshop, reports: ReportService) -> None:
    """A forecast over nothing would print an empty screen and say the shop is owed nothing."""
    with pytest.raises(ValidationError, match="at least one"):
        reports.forecast(weeks=0)
    with pytest.raises(ValidationError, match="at least one"):
        reports.forecast_by_customer(weeks=0)


def test_a_bill_due_on_a_sunday_night_belongs_to_the_next_week_in_cairo(
    shop: Workshop, clock: FixedClock
) -> None:
    """Sunday at eleven at night in UTC is Monday in Cairo, and Monday starts a new week there."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    issued = from_iso(str(invoice.issued_at))
    sunday = issued.date() + timedelta(days=(6 - issued.date().weekday()) % 7 or 7)
    due = datetime.combine(sunday, time(23, 0), tzinfo=timezone.utc)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", (to_iso(due), invoice.number)
    )
    moment = due - timedelta(days=1)

    utc_rows = ReportService(shop.database, FixedClock(moment), "USD").forecast(weeks=8)
    cairo_rows = ReportService(shop.database, FixedClock(moment, "Africa/Cairo"), "USD").forecast(
        weeks=8
    )

    assert utc_rows and cairo_rows
    assert utc_rows[0].week != cairo_rows[0].week
    shop_day = day_of(due, "Africa/Cairo")
    monday = shop_day - timedelta(days=shop_day.weekday())
    assert cairo_rows[0].week == monday.isoformat()


def test_money_already_late_is_not_money_to_come(shop: Workshop, clock: FixedClock) -> None:
    """Read by account, the forecast starts at the shop's midnight: a bill due before it is late,
    and late money belongs to the reminder, not to what is expected to arrive."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    issued = from_iso(str(invoice.issued_at))
    due = (issued + timedelta(days=30)).replace(hour=21, minute=0)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", (to_iso(due), invoice.number)
    )
    moment = due.replace(hour=22, minute=40)

    utc_rows = ReportService(shop.database, FixedClock(moment), "USD").forecast_by_customer(weeks=8)
    cairo_rows = ReportService(
        shop.database, FixedClock(moment, "Africa/Cairo"), "USD"
    ).forecast_by_customer(weeks=8)

    assert [row.customer_code for row in utc_rows] == ["ACME"]
    assert cairo_rows == []


def test_the_site_view_names_the_address_the_work_was_done_at(
    shop: Workshop, reports: ReportService
) -> None:
    """The site is on the job, not on the bill, so the view proves the join is right."""
    shop.billing.invoice(shop.released(), actor="ops")

    sites = reports.forecast_by_site(weeks=8)

    assert [row.site_code for row in sites] == ["MAIN"]
    assert sites[0].customer_code == "ACME"
    assert sites[0].due.minor == sum(row.due.minor for row in reports.forecast(weeks=8))


def test_a_window_of_no_weeks_is_refused_by_the_site_view(reports: ReportService) -> None:
    """The three views share the rule about the window, so none of them can be asked for none."""
    with pytest.raises(ValidationError, match="at least one"):
        reports.forecast_by_site(weeks=0)
