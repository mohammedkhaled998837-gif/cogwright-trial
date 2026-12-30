"""The fleet and labour shapes: a model, a status count, a month of hours."""

from __future__ import annotations

from cogwright.domain.report_types_fleet import (
    FleetModel,
    LabourMonth,
    PartsMonth,
    SiteMargin,
    StatusFleet,
    TechnicianHours,
)
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money


def test_a_fleet_model_line_counts_the_units_and_what_they_billed() -> None:
    row = FleetModel(
        manufacturer="Acme",
        model_code="NK-65",
        units=3,
        in_service=2,
        jobs=4,
        invoiced=Money(20000, "USD"),
    )
    assert row.in_service == 2
    assert row.invoiced == Money(20000, "USD")


def test_a_status_fleet_line_counts_the_sites_too() -> None:
    row = StatusFleet(status="in_service", units=4, sites=2)
    assert row.units == 4
    assert row.sites == 2


def test_a_site_margin_line_keeps_labour_and_parts_apart() -> None:
    row = SiteMargin(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        jobs=2,
        labour=Money(15000, "USD"),
        parts=Money(5000, "USD"),
        parts_cost=Money(3000, "USD"),
    )
    assert row.labour == Money(15000, "USD")


def test_a_parts_month_keeps_the_margin() -> None:
    row = PartsMonth(
        month="2026-03",
        lines=4,
        quantity=6,
        revenue=Money(20000, "USD"),
        cost=Money(8000, "USD"),
        margin=Money(12000, "USD"),
    )
    assert row.margin == Money(12000, "USD")


def test_a_technician_hours_line_carries_what_the_hours_sold_for() -> None:
    row = TechnicianHours(technician="tech", lines=3, hours=Hours(700), value=Money(24000, "USD"))
    assert row.hours == Hours(700)


def test_a_labour_month_adds_the_lines_up() -> None:
    row = LabourMonth(month="2026-03", lines=3, hours=Hours(1200), value=Money(24000, "USD"))
    assert row.lines == 3
