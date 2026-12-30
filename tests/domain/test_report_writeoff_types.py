"""The write-off shapes: the netting, and the row the boards print."""

from __future__ import annotations

from cogwright.domain.report_writeoff_types import WriteOffNetRow, WrittenOffRow
from cogwright.specs.money import Money


def test_the_net_is_what_the_line_cost() -> None:
    """Written off less recovered, in the currency the write-off was kept in."""
    row = WriteOffNetRow(
        customer_code="ACME",
        write_offs=2,
        written_off=Money(20000, "USD"),
        recoveries=1,
        recovered=Money(5000, "USD"),
    )
    assert row.net == Money(15000, "USD")


def test_a_line_with_nothing_recovered_costs_the_whole_write_off() -> None:
    row = WriteOffNetRow(
        customer_code="ACME",
        write_offs=1,
        written_off=Money(12538, "USD"),
        recoveries=0,
        recovered=Money.zero("USD"),
    )
    assert row.net == Money(12538, "USD")


def test_the_write_off_row_keeps_what_is_still_owed_apart() -> None:
    """A partial write-off is not a closed account, so the two figures stay separate."""
    row = WrittenOffRow(
        number="INV-2026-00001",
        customer_code="ACME",
        written_off=Money(500, "USD"),
        outstanding=Money(12538, "USD"),
    )
    assert row.written_off == Money(500, "USD")
    assert row.outstanding == Money(12538, "USD")
