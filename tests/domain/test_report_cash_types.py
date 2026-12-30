"""The cash shapes: what a month and a site add up to."""

from __future__ import annotations

from cogwright.domain.report_cash_types import CashMonth, CashSiteRow, CashTotals
from cogwright.specs.money import Money


def test_a_cash_month_counts_the_movements_as_well_as_the_money() -> None:
    """A month of two receipts and one refund keeps the counts beside the figures."""
    month = CashMonth(
        month="2026-03",
        receipts=2,
        received=Money(12538, "USD"),
        refunds=1,
        refunded=Money(500, "USD"),
        net=Money(12038, "USD"),
    )
    assert month.receipts == 2
    assert month.net == Money(12038, "USD")


def test_a_cash_site_row_carries_the_site_beside_the_money() -> None:
    row = CashSiteRow(
        month="2026-03",
        site_code="MAIN",
        site_name="Main works",
        receipts=1,
        received=Money(12538, "USD"),
        refunds=0,
        refunded=Money.zero("USD"),
        net=Money(12538, "USD"),
    )
    assert row.site_code == "MAIN"
    assert row.received == Money(12538, "USD")


def test_the_totals_add_the_months_up() -> None:
    totals = CashTotals(
        months=3,
        receipts=6,
        received=Money(30000, "USD"),
        refunds=1,
        refunded=Money(500, "USD"),
        net=Money(29500, "USD"),
    )
    assert totals.months == 3
    assert totals.net == Money(29500, "USD")
