"""The refund report: money that went back out, and the reason written on it."""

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


def _refunded(shop: Workshop, amount: Money, reason: str) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=amount)
    shop.billing.refund(number, actor="ops", amount=amount, reason=reason)


def test_a_quiet_month_has_no_refunds(shop: Workshop, reports: ReportService) -> None:
    assert reports.refunds() == []
    assert reports.refunds_by_reason() == []


def test_a_refund_carries_its_reason_and_the_bill_it_came_off(
    shop: Workshop, reports: ReportService
) -> None:
    _refunded(shop, Money(900), "returned the pump")
    rows = reports.refunds()
    assert len(rows) == 1
    assert rows[0].amount == Money(900)
    assert rows[0].reason == "returned the pump"
    assert rows[0].customer_code == "ACME"
    assert rows[0].invoice_number.startswith("INV-")


def test_refunds_group_by_the_reason_written_on_them(
    shop: Workshop, reports: ReportService
) -> None:
    # Two refunds on one bill: the shop can give money back twice for different reasons.
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(1200))
    shop.billing.refund(number, actor="ops", amount=Money(500), reason="returned the pump")
    shop.billing.refund(number, actor="ops", amount=Money(700), reason="goodwill")
    totals = reports.refunds_by_reason()
    assert [(row.reason, row.refunded) for row in totals] == [
        ("goodwill", Money(700)),
        ("returned the pump", Money(500)),
    ]
    assert totals[0].refunds == 1


def test_the_window_cuts_the_refunds_it_leaves_out(shop: Workshop, reports: ReportService) -> None:
    _refunded(shop, Money(400), "goodwill")
    assert reports.refunds(until="2000-01-01") == []
    assert reports.refunds(since="2000-01-01") != []
    assert reports.refunds_by_reason(until="2000-01-01") == []


def test_a_malformed_date_is_refused(shop: Workshop, reports: ReportService) -> None:
    with pytest.raises(ValidationError):
        reports.refunds(since="2026-3-4")


def test_the_reasons_can_be_read_a_quarter_at_a_time(
    shop: Workshop, reports: ReportService
) -> None:
    """A shop paying for the same mistake every month sees it in one row per quarter."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2000))
    shop.billing.refund(number, actor="ops", amount=Money(700), reason="goodwill")
    shop.billing.refund(number, actor="ops", amount=Money(300), reason="damaged")

    rows = reports.refund_reasons_by_quarter()
    assert {(row.reason, row.quarter) for row in rows} == {
        ("goodwill", "2026-Q1"),
        ("damaged", "2026-Q1"),
    }
    assert sum(row.refunded.minor for row in rows) == 1000
    assert sum(row.refunds for row in rows) == 2


def test_the_reason_quarters_add_up_to_the_reason_totals(
    shop: Workshop, reports: ReportService
) -> None:
    """The quarters are the month rows added up, so the two views cannot disagree."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2000))
    shop.billing.refund(number, actor="ops", amount=Money(700), reason="goodwill")
    shop.billing.refund(number, actor="ops", amount=Money(300), reason="goodwill")

    reasons = reports.refunds_by_reason()
    quarters = reports.refund_reasons_by_quarter()
    assert sum(row.refunded.minor for row in reasons) == sum(row.refunded.minor for row in quarters)
    assert sum(row.refunds for row in reasons) == sum(row.refunds for row in quarters)
