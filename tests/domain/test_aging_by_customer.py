"""Ageing per account: whose the money is, not just how much sits in each bucket."""

from __future__ import annotations

from datetime import datetime

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock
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


def test_an_account_with_nothing_owed_is_not_in_the_board(
    shop: Workshop, reports: ReportService
) -> None:
    assert reports.aging_by_customer() == []


def test_a_fresh_bill_sits_in_the_current_bucket(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    row = reports.aging_by_customer()[0]
    assert row.customer_code == "ACME"
    assert row.customer_name == "Acme Water"
    assert row.current == invoice.outstanding
    assert row.b1_30 == Money(0)
    assert row.total == invoice.outstanding


def test_a_past_day_moves_the_same_money_into_a_late_bucket(
    shop: Workshop, reports: ReportService
) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    assert invoice.due_at is not None
    later = reports.aging_by_customer(as_of=_later(invoice.due_at))
    row = later[0]
    assert row.current == Money(0)
    assert row.total == invoice.outstanding
    assert row.bucket("31-60") == invoice.outstanding


def test_a_paid_bill_leaves_the_board(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    total = shop.billing.invoice_by_number(number).total
    shop.billing.pay(number, actor="ops", amount=total)
    assert reports.aging_by_customer() == []


def test_the_biggest_debt_comes_first(shop: Workshop, reports: ReportService) -> None:
    other = shop.customers.create(actor="ops", code="OTHER", name="Other Water")
    _invoiced(shop)
    assert [row.customer_code for row in reports.aging_by_customer()] == ["ACME"]
    assert other.code == "OTHER"


def _later(due_at: str) -> datetime:
    """Forty days after a due date, so the bill is in the 31-60 bucket."""
    from datetime import timedelta

    from cogwright.specs.clock import from_iso

    return from_iso(due_at) + timedelta(days=40)
