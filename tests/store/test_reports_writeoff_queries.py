"""The write-off and recovery queries, on their own."""

from __future__ import annotations

from cogwright.store.reports_money import MoneyQueries
from cogwright.store.reports_writeoff_queries import (
    _RECOVERIES_BY_MONTH_SQL,
    _WRITE_OFFS_BY_MONTH_SQL,
    _WRITTEN_OFF_INVOICES_SQL,
    WriteOffQueries,
)


def test_the_write_off_sql_reads_the_table_it_names() -> None:
    """A write-off is a row in its own table, and the queries read that table, not a column."""
    for sql in (_WRITTEN_OFF_INVOICES_SQL, _WRITE_OFFS_BY_MONTH_SQL):
        assert "invoice_write_offs" in sql


def test_the_recovery_sql_reads_the_recoveries_it_counts() -> None:
    """A recovery is its own row, dated by the day the money came back, not by the bill."""
    assert "recovered_at" in _RECOVERIES_BY_MONTH_SQL
    assert "GROUP BY" in _RECOVERIES_BY_MONTH_SQL


def test_the_money_queries_carry_the_write_off_queries() -> None:
    """The class the reports call still answers the write-off and recovery statements."""
    assert issubclass(MoneyQueries, WriteOffQueries)
    for name in ("written_off_invoices", "recoveries_by_month", "write_off_net", "recovery_totals"):
        assert hasattr(MoneyQueries, name)
