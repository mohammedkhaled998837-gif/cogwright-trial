"""Every report that answers "what is owed" has to answer the same number.

The money rule lives in one view, but the reports read it through different queries and
different services, and each one is a place the rule can drift. This file puts a bill
through payment, credit and void, and makes the reports agree out loud.
"""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.domain.statements import StatementService
from cogwright.specs.clock import FixedClock
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(shop: Workshop) -> ReportService:
    return ReportService(shop.database, shop.clock, "USD")


def _account(shop: Workshop) -> str:
    return shop.customers.by_code("ACME").id


def test_every_owed_figure_agrees_after_a_payment_and_a_credit(
    shop: Workshop, reports: ReportService
) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2538))
    shop.billing.credit(number, actor="ops", amount=Money(4000), reason="goodwill")

    invoice = shop.billing.invoice_by_number(number)
    statement = StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    statement_of_account = statement.statement(_account(shop))
    receivables = reports.receivables()
    revenue = reports.revenue_by_customer(days=90)

    owed = invoice.outstanding
    assert owed == Money(6000)
    assert statement_of_account.outstanding == owed
    assert sum((row.outstanding for row in receivables), Money.zero("USD")) == owed
    assert revenue[0].outstanding == owed
    assert revenue[0].paid == invoice.paid


def test_the_tax_report_agrees_with_the_notes_it_came_from(
    shop: Workshop, reports: ReportService, database: Database
) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.credit(number, actor="ops", amount=Money(2000), reason="goodwill")

    invoiced, credited, net = reports.tax_collected(days=90)
    invoice = shop.billing.invoice_by_number(number)
    notes = database.scalar("SELECT sum(tax_minor) FROM credit_notes")

    assert invoiced == invoice.tax
    assert credited == Money(int(notes or 0), "USD")
    assert net == invoiced - credited


def test_a_void_bill_is_owed_by_nobody(shop: Workshop, reports: ReportService) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.void(number, actor="ops")

    statement = StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))

    assert reports.receivables() == []
    assert reports.overdue_invoices() == []
    assert reports.revenue_by_customer(days=90) == []
    assert statement.statement(_account(shop)).outstanding == Money(0)
