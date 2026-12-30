"""The stock and quote shapes: a shelf, a variance and a quotation line."""

from __future__ import annotations

from cogwright.domain.report_types_stock import (
    ClassVariance,
    CustomerQuotes,
    MaintenanceRow,
    SiteRevenue,
    StockRow,
)
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money


def test_a_stock_row_says_whether_the_shelf_is_short() -> None:
    row = StockRow(
        sku="BRG-1",
        name="Bearing",
        part_class="bearing",
        stock_on_hand=4,
        reorder_point=10,
        value=Money(5000, "USD"),
        below_reorder=True,
    )
    assert row.below_reorder is True
    assert row.stock_on_hand == 4


def test_a_class_variance_line_keeps_short_and_over_apart() -> None:
    row = ClassVariance(part_class="bearing", counts=2, variances=1, units_lost=-1, short=1, over=0)
    assert row.units_lost == -1


def test_a_site_revenue_line_keeps_paid_and_owed_apart() -> None:
    row = SiteRevenue(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        invoices=2,
        invoiced=Money(20000, "USD"),
        paid=Money(15000, "USD"),
        outstanding=Money(5000, "USD"),
    )
    assert row.outstanding == Money(5000, "USD")


def test_a_maintenance_line_carries_the_next_service() -> None:
    row = MaintenanceRow(
        serial_number="SN-1",
        tag="",
        customer_code="ACME",
        running=Hours(3800),
        due_at=Hours(4000),
        remaining=Hours(200),
    )
    assert row.remaining == Hours(200)


def test_a_customer_quote_line_carries_the_soonest_expiry() -> None:
    row = CustomerQuotes(
        customer_code="ACME",
        customer_name="Acme Water",
        quotations=2,
        value=Money(20000, "USD"),
        soonest_expires_at="2026-04-01",
    )
    assert row.soonest_expires_at == "2026-04-01"
