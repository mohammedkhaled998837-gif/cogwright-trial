"""The reminder: what one account has let go past its due date."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock, from_iso, to_iso
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(database: Database, clock: FixedClock) -> ReportService:
    return ReportService(database, clock, "USD")


def test_a_bill_not_yet_due_is_not_in_the_reminder(shop: Workshop, reports: ReportService) -> None:
    """A reminder names what is late; a bill still inside its terms is not late."""
    shop.billing.invoice(shop.released(), actor="ops")

    assert reports.reminder("ACME") == []


def test_a_late_bill_is_named_with_what_is_still_owed(shop: Workshop, clock: FixedClock) -> None:
    """Reading the same book two months on finds the bill, because by then it is late."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    later = FixedClock(clock.now() + timedelta(days=90))

    bills = ReportService(shop.database, later, "USD").reminder("ACME")

    assert [bill.number for bill in bills] == [invoice.number]
    assert bills[0].outstanding == invoice.outstanding


def test_an_unknown_account_gets_no_reminder(reports: ReportService) -> None:
    """Nothing overdue and no such account look the same from here: no letter either way."""
    assert reports.reminder("NOPE") == []


def test_a_reminder_needs_an_account(reports: ReportService) -> None:
    """An empty reference would ask the database for every account's late bills at once."""
    with pytest.raises(ValidationError, match="needs an account"):
        reports.reminder("   ")


def test_the_shop_day_decides_what_is_late_not_the_utc_day(
    shop: Workshop, clock: FixedClock
) -> None:
    """At half past midnight in Cairo a bill due at eleven the night before is late there and not
    in UTC, because the UTC day has not turned yet. The report has to answer for the shop."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    issued = from_iso(str(invoice.issued_at))
    due = (issued + timedelta(days=30)).replace(hour=21, minute=0)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", (to_iso(due), invoice.number)
    )
    # 22:10 UTC is ten past midnight in Cairo, so the shop has moved to the next day.
    moment = due.replace(hour=22, minute=10)

    utc_reading = ReportService(shop.database, FixedClock(moment), "USD").reminder("ACME")
    cairo_reading = ReportService(
        shop.database, FixedClock(moment, "Africa/Cairo"), "USD"
    ).reminder("ACME")

    assert utc_reading == []
    assert [bill.number for bill in cairo_reading] == [invoice.number]
