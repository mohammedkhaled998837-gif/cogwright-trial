"""The tax report: charged on the bills, given back on the credit notes, by period."""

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


def test_a_month_with_no_bills_has_no_tax(shop: Workshop, reports: ReportService) -> None:
    assert reports.tax_periods() == []


def test_a_bill_charges_tax_in_its_own_month(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    rows = reports.tax_periods()
    assert [row.period for row in rows] == ["2026-03"]
    assert rows[0].charged == invoice.tax
    assert rows[0].notes == 0
    assert rows[0].net == invoice.tax


def test_a_credit_note_gives_tax_back_in_the_bill_s_month(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.credit(number, actor="ops", amount=Money(1000), reason="short delivery")
    row = reports.tax_periods()[0]
    assert row.notes == 1
    assert row.credited.minor > 0
    assert row.net == Money(invoice.tax.minor - row.credited.minor)


def test_the_quarter_adds_up_the_months(shop: Workshop, reports: ReportService) -> None:
    _invoiced(shop)
    months = reports.tax_periods()
    quarters = reports.tax_periods(quarter=True)
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert sum(row.charged.minor for row in months) == sum(row.charged.minor for row in quarters)
    assert sum(row.net.minor for row in months) == sum(row.net.minor for row in quarters)


def test_the_window_leaves_out_the_months_before_it(shop: Workshop, reports: ReportService) -> None:
    _invoiced(shop)
    assert reports.tax_periods(since="2026-04-01") == []
    assert reports.tax_periods(until="2026-03-01") == []
    assert reports.tax_periods(since="2026-03-01", until="2026-04-01") != []


def test_a_malformed_date_is_refused(shop: Workshop, reports: ReportService) -> None:
    with pytest.raises(ValidationError):
        reports.tax_periods(until="2026-4-1")


def test_the_tax_can_be_read_per_account(shop: Workshop, reports: ReportService) -> None:
    """What a customer was charged, which is the question that arrives as a phone call."""
    number = _invoiced(shop)
    shop.billing.credit(number, actor="ops", amount=Money(1000), reason="goodwill")

    rows = reports.tax_by_customer()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].invoices == 1
    assert rows[0].charged == Money(1588)
    assert rows[0].notes == 1
    assert rows[0].credited == Money(127)
    assert rows[0].net == Money(1461)


def test_the_account_tax_adds_up_to_the_month_tax(shop: Workshop, reports: ReportService) -> None:
    """The accounts are the month rows added up, so the two reports cannot drift apart."""
    number = _invoiced(shop)
    shop.billing.credit(number, actor="ops", amount=Money(1000), reason="goodwill")

    months = reports.tax_periods()
    accounts = reports.tax_by_customer()
    assert sum(row.charged.minor for row in months) == sum(row.charged.minor for row in accounts)
    assert sum(row.credited.minor for row in months) == sum(row.credited.minor for row in accounts)


def test_an_account_with_no_bill_is_in_no_tax_report(
    shop: Workshop, reports: ReportService
) -> None:
    """A shop with nothing billed has no tax to attribute to anyone."""
    assert reports.tax_by_customer() == []
