"""The stock position queries: the shelf, its value and the counts taken of it."""

from __future__ import annotations

from cogwright.store.reports import ReportQueries
from cogwright.store.reports_stock_position import (
    _STOCK_COUNT_VARIANCES_SQL,
    _STOCK_COUNTS_SQL,
    _STOCK_POSITION_SQL,
    StockPositionQueries,
)


def test_the_position_sql_reads_the_stock_table() -> None:
    """A position is the stock table grouped, never a stored total."""
    for sql in (_STOCK_POSITION_SQL, _STOCK_COUNTS_SQL):
        assert "stock" in sql


def test_a_variance_is_a_counted_quantity_against_the_expected_one() -> None:
    """A variance only exists where a count disagreed with the shelf."""
    assert "counted" in _STOCK_COUNT_VARIANCES_SQL
    assert "GROUP BY" in _STOCK_COUNT_VARIANCES_SQL


def test_the_report_queries_carry_the_stock_position() -> None:
    """The composed query object still answers the stock statements after the move."""
    assert issubclass(ReportQueries, StockPositionQueries)
    for name in ("stock_position", "stock_value", "stock_counts", "stock_count_variances"):
        assert hasattr(ReportQueries, name)
