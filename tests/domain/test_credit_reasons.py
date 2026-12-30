"""The credit notes added up by the reason the shop gave."""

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


def test_two_notes_for_one_reason_are_one_row(shop: Workshop, reports: ReportService) -> None:
    """The reason is what an owner acts on, so two notes for the same reason are one line."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.credit(number, actor="ops", amount=Money(1000, "USD"), reason="goodwill")
    shop.billing.credit(number, actor="ops", amount=Money(500, "USD"), reason="goodwill")

    reasons = reports.credit_reasons()

    assert [row.reason for row in reasons] == ["goodwill"]
    assert reasons[0].notes == 2
    assert reasons[0].credited == Money(1500, "USD")


def test_the_biggest_reason_leads(shop: Workshop, reports: ReportService) -> None:
    """The reason that costs the most is the first line, because that is the one to fix."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.credit(number, actor="ops", amount=Money(500, "USD"), reason="paperwork")
    shop.billing.credit(number, actor="ops", amount=Money(2000, "USD"), reason="job redone")

    assert [row.reason for row in reports.credit_reasons()] == ["job redone", "paperwork"]


def test_the_notes_add_up_by_account_as_well_as_by_reason(
    shop: Workshop, reports: ReportService
) -> None:
    """One account with two reasons is one account: the two views total the same money."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.credit(number, actor="ops", amount=Money(500, "USD"), reason="paperwork")
    shop.billing.credit(number, actor="ops", amount=Money(700, "USD"), reason="job redone")

    by_reason = reports.credit_reasons()
    by_account = reports.credit_notes_by_customer()

    assert [row.customer_code for row in by_account] == ["ACME"]
    assert by_account[0].notes == 2
    assert by_account[0].credited.minor == sum(row.credited.minor for row in by_reason)


def test_the_month_view_adds_the_same_money_up(shop: Workshop, reports: ReportService) -> None:
    """Three views of one set of notes have to total the same figure."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.credit(number, actor="ops", amount=Money(500, "USD"), reason="paperwork")
    shop.billing.credit(number, actor="ops", amount=Money(700, "USD"), reason="job redone")

    months = reports.credit_months()
    accounts = reports.credit_notes_by_customer()

    assert [row.month for row in months] == ["2026-03"]
    assert months[0].notes == 2
    assert months[0].credited.minor == accounts[0].credited.minor
