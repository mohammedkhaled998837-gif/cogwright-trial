"""The credit report: how much room an account has left before it is over its limit."""

from __future__ import annotations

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


def _account(shop: Workshop) -> str:
    return shop.customers.by_code("ACME").id


def _invoiced(shop: Workshop) -> str:
    return shop.billing.invoice(shop.released(), actor="ops").number


def test_an_account_without_a_limit_is_not_in_the_report(
    shop: Workshop, reports: ReportService
) -> None:
    _invoiced(shop)
    assert reports.credit_positions() == []


def test_a_limit_with_nothing_owed_shows_the_whole_limit_as_room(
    shop: Workshop, reports: ReportService
) -> None:
    shop.customers.set_credit_limit(_account(shop), actor="ops", limit=Money(50_000))
    rows = reports.credit_positions()
    assert len(rows) == 1
    assert rows[0].limit == Money(50_000)
    assert rows[0].open_balance == Money(0)
    assert rows[0].headroom == Money(50_000)
    assert rows[0].over_limit is False


def test_the_open_balance_comes_off_the_headroom(shop: Workshop, reports: ReportService) -> None:
    shop.customers.set_credit_limit(_account(shop), actor="ops", limit=Money(50_000))
    _invoiced(shop)
    row = reports.credit_positions()[0]
    assert row.open_invoices == 1
    assert row.open_balance == Money(12538)
    assert row.headroom == Money(50_000 - 12538)
    assert row.over_limit is False


def test_a_paid_bill_gives_the_room_back(shop: Workshop, reports: ReportService) -> None:
    shop.customers.set_credit_limit(_account(shop), actor="ops", limit=Money(50_000))
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(12538))
    row = reports.credit_positions()[0]
    assert row.open_balance == Money(0)
    assert row.open_invoices == 0
    assert row.headroom == Money(50_000)


def test_an_account_past_its_limit_is_flagged_and_can_be_listed_alone(
    shop: Workshop, reports: ReportService
) -> None:
    # The bill goes on first: the limit is checked when an invoice is raised, so an account
    # can only be found over its limit after the limit was lowered under it.
    _invoiced(shop)
    shop.customers.set_credit_limit(_account(shop), actor="ops", limit=Money(1000))
    row = reports.credit_positions()[0]
    assert row.over_limit is True
    assert row.headroom.minor < 0
    assert [position.customer_code for position in reports.credit_positions(over_only=True)] == [
        "ACME"
    ]


def test_the_tightest_account_comes_first(shop: Workshop, reports: ReportService) -> None:
    tight = shop.customers.create(actor="ops", code="TIGHT", name="Tight Water")
    shop.customers.set_credit_limit(tight.id, actor="ops", limit=Money(100))
    shop.customers.set_credit_limit(_account(shop), actor="ops", limit=Money(90_000))
    _invoiced(shop)
    rows = reports.credit_positions()
    assert [row.customer_code for row in rows] == ["TIGHT", "ACME"]
