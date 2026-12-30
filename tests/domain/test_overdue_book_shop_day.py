"""A bill is late from the shop's midnight, not from the UTC one."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock, from_iso, to_iso
from cogwright.specs.collections import step_for
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_bill_due_tonight_is_not_late_until_the_shop_day_turns(shop: Workshop) -> None:
    """At ten past midnight in Cairo the shop is on a new day, and the bill due last night is late
    there while the UTC clock still reads the evening before."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    issued = from_iso(str(invoice.issued_at))
    due = (issued + timedelta(days=30)).replace(hour=21, minute=0)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", (to_iso(due), invoice.number)
    )
    moment = due.replace(hour=22, minute=40)

    utc_rows = ReportService(shop.database, FixedClock(moment), "USD").overdue_invoices()
    cairo_rows = ReportService(
        shop.database, FixedClock(moment, "Africa/Cairo"), "USD"
    ).overdue_invoices()

    assert utc_rows == []
    assert [row.number for row in cairo_rows] == [invoice.number]


def test_the_overdue_book_per_account_follows_the_same_day(shop: Workshop) -> None:
    """One rule for the three overdue reads: they must not disagree about who is late."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    issued = from_iso(str(invoice.issued_at))
    due = (issued + timedelta(days=30)).replace(hour=21, minute=0)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", (to_iso(due), invoice.number)
    )
    moment = due.replace(hour=22, minute=40)

    reports = ReportService(shop.database, FixedClock(moment, "Africa/Cairo"), "USD")

    assert [row.customer_code for row in reports.overdue_by_customer()] == ["ACME"]
    assert [row.site_code for row in reports.overdue_by_site()] == ["MAIN"]


def test_the_overdue_book_can_be_read_by_the_notice_it_has_earned(shop: Workshop) -> None:
    """A bill thirty days late sits on the rung the chase command would send from."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    issued = from_iso(str(invoice.issued_at))
    due = (issued + timedelta(days=30)).replace(hour=9, minute=0)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", (to_iso(due), invoice.number)
    )
    moment = due + timedelta(days=30)
    reports = ReportService(shop.database, FixedClock(moment, "Africa/Cairo"), "USD")

    rows = reports.overdue_by_step()
    step = step_for(30)

    assert step is not None
    assert [row.step for row in rows] == [step.code]
    assert rows[0].invoices == 1
    assert rows[0].oldest_days == 30
    assert rows[0].due == sum((bill.due for bill in reports.overdue_invoices()), Money(0))


def test_a_book_that_is_late_on_no_rung_has_no_step_report(shop: Workshop) -> None:
    """Nothing overdue is nothing to report, and the step view agrees with the bill list."""
    reports = ReportService(shop.database, shop.clock, "USD")

    assert reports.overdue_by_step() == []
    assert reports.overdue_invoices() == []
