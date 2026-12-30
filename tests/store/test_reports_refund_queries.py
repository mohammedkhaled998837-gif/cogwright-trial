"""The refund queries: the SQL the cash book reads, kept in its own module."""

from __future__ import annotations

from cogwright.store.reports_cash import CashQueries
from cogwright.store.reports_refunds import (
    _REFUNDS_BY_MONTH_SQL,
    _REFUNDS_BY_REASON_SQL,
    _REFUNDS_SQL,
)


def test_the_refund_sql_names_the_refund_table() -> None:
    """Every refund query reads the table the refunds are written to."""
    for sql in (_REFUNDS_SQL, _REFUNDS_BY_MONTH_SQL, _REFUNDS_BY_REASON_SQL):
        assert "invoice_refunds" in sql


def test_the_cash_queries_expose_the_refund_trails() -> None:
    """The class that hangs the statements together still carries the refund ones."""
    assert hasattr(CashQueries, "refunds")
    assert hasattr(CashQueries, "refund_reasons_by_month")
