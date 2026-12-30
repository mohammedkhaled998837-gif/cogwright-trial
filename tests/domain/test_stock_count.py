"""Stock counts: the shelf corrected to what is really there, and the difference recorded."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_count_short_of_the_shelf_brings_the_shelf_down(shop: Workshop) -> None:
    part = shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="quarterly")
    assert part.stock_on_hand == 7
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 7


def test_a_count_over_the_shelf_brings_it_up(shop: Workshop) -> None:
    part = shop.catalogue.count_stock(
        actor="store", sku="BRG-6205", counted=12, reason="found a box"
    )
    assert part.stock_on_hand == 12


def test_a_count_that_agrees_is_still_recorded(shop: Workshop) -> None:
    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=10, reason="quarterly")
    entries = AuditTrail(shop.database, shop.clock).history(entity="part")
    assert next(entry.action for entry in entries) == "part.count"
    assert entries[0].payload["variance"] == 0


def test_a_count_records_what_the_shelf_said_and_what_was_found(shop: Workshop) -> None:
    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="two went missing")
    entries = AuditTrail(shop.database, shop.clock).history(entity="part")
    assert entries[0].payload == {
        "sku": "BRG-6205",
        "shelf": 10,
        "counted": 7,
        "variance": -3,
        "reason": "two went missing",
    }


def test_a_count_needs_a_reason(shop: Workshop) -> None:
    with pytest.raises(ValidationError, match="needs a reason"):
        shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="  ")


def test_a_negative_count_is_refused(shop: Workshop) -> None:
    with pytest.raises(ValidationError, match="cannot be negative"):
        shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=-1, reason="typo")


def test_a_count_of_an_unknown_part_is_refused(shop: Workshop) -> None:
    from cogwright.specs.errors import NotFoundError

    with pytest.raises(NotFoundError, match="no such part"):
        shop.catalogue.count_stock(actor="store", sku="NOPE-1", counted=1, reason="quarterly")


def test_a_count_is_a_record_the_report_can_read(shop: Workshop) -> None:
    from cogwright.domain.reports import ReportService

    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="two missing")
    rows = ReportService(shop.database, shop.clock, "USD").stock_counts(days=30)
    assert len(rows) == 1
    assert rows[0].sku == "BRG-6205"
    assert rows[0].shelf_before == 10
    assert rows[0].counted == 7
    assert rows[0].variance == -3
    assert rows[0].reason == "two missing"
    assert rows[0].actor == "store"


def test_the_report_puts_the_worst_difference_first(shop: Workshop) -> None:
    from cogwright.domain.reports import ReportService

    shop.catalogue.register_part(
        actor="store",
        sku="SEAL-01",
        name="Seal",
        part_class=shop.part.part_class,
        unit_cost=shop.part.unit_cost,
        unit_price=shop.part.unit_price,
        stock_on_hand=20,
    )
    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=9, reason="one missing")
    shop.catalogue.count_stock(actor="store", sku="SEAL-01", counted=12, reason="eight missing")
    rows = ReportService(shop.database, shop.clock, "USD").stock_counts(days=30)
    assert [row.sku for row in rows] == ["SEAL-01", "BRG-6205"]


def test_a_count_outside_the_window_is_not_reported(shop: Workshop) -> None:
    from datetime import timedelta

    from cogwright.domain.reports import ReportService
    from cogwright.specs.clock import FixedClock

    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="two missing")
    later = FixedClock(shop.clock.now() + timedelta(days=10))
    assert ReportService(shop.database, later, "USD").stock_counts(days=5) == []


def test_the_count_variances_can_be_read_per_class(shop: Workshop, database: Database) -> None:
    """Which kind of part the shelf keeps losing, which one count cannot say."""
    from cogwright.domain.reports import ReportService

    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="short")
    reports = ReportService(database, shop.clock, "USD")

    rows = reports.stock_count_variances()
    assert [row.part_class for row in rows] == ["bearing"]
    assert rows[0].counts == 1
    assert rows[0].variances == 1
    assert rows[0].units_lost == -3
    assert rows[0].short == 3
    assert rows[0].over == 0


def test_a_class_that_gained_units_reads_as_over(shop: Workshop, database: Database) -> None:
    """Three missing and six extra is three gained on the net, and two stories in the columns."""
    from cogwright.domain.reports import ReportService

    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="short")
    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=13, reason="found")
    reports = ReportService(database, shop.clock, "USD")

    row = reports.stock_count_variances()[0]
    assert row.counts == 2
    assert row.variances == 2
    assert row.short == 3
    assert row.over == 6
    assert row.units_lost == 3


def test_a_count_that_found_nothing_is_still_counted(shop: Workshop, database: Database) -> None:
    """The counts column says how much checking was done, not only how much was wrong."""
    from cogwright.domain.reports import ReportService

    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=10, reason="check")
    reports = ReportService(database, shop.clock, "USD")

    row = reports.stock_count_variances()[0]
    assert row.counts == 1
    assert row.variances == 0
    assert row.units_lost == 0
