"""The daily cash report groups by the shop's day, not the UTC day the payment is stored with."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_payment_after_midnight_in_cairo_is_counted_on_the_next_day(shop: Workshop) -> None:
    """Ten past midnight in Cairo is stored at 22:10 the day before in UTC; the till belongs to
    the day the shop took the money, so the two readings name different days."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    paid_at = datetime(2026, 3, 4, 22, 10, tzinfo=timezone.utc)
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.outstanding)
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = ? WHERE invoice_id = ?",
        (paid_at.strftime("%Y-%m-%dT%H:%M:%S.000Z"), invoice.id),
    )
    moment = paid_at.replace(hour=22, minute=30)

    utc_day = ReportService(shop.database, FixedClock(moment), "USD").cash_by_day()
    cairo_day = ReportService(
        shop.database, FixedClock(moment, "Africa/Cairo"), "USD"
    ).cash_by_day()

    assert [row.day for row in utc_day] == ["2026-03-04"]
    assert [row.day for row in cairo_day] == ["2026-03-05"]


def test_a_sunday_night_payment_belongs_to_the_next_week_in_cairo(shop: Workshop) -> None:
    """Sunday at eleven at night in UTC is Monday in Cairo, and Monday starts a new week there."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    paid_at = datetime(2026, 3, 8, 23, 0, tzinfo=timezone.utc)  # a Sunday night
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.outstanding)
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = ? WHERE invoice_id = ?",
        (paid_at.strftime("%Y-%m-%dT%H:%M:%S.000Z"), invoice.id),
    )
    moment = paid_at.replace(hour=23, minute=30)

    utc_week = ReportService(shop.database, FixedClock(moment), "USD").cash_by_week()
    cairo_week = ReportService(
        shop.database, FixedClock(moment, "Africa/Cairo"), "USD"
    ).cash_by_week()

    assert utc_week[0].week != cairo_week[0].week
    assert cairo_week[0].week == "2026-03-09"
