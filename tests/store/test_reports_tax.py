"""The tax queries: their SQL, and the class that carries them."""

from __future__ import annotations

from cogwright.store.reports_cash import CashQueries
from cogwright.store.reports_tax import _TAX_BY_CUSTOMER_SQL, _TAX_BY_MONTH_SQL, TaxQueries


def test_the_tax_sql_reads_the_bill_and_the_note_tables() -> None:
    """Tax is charged on a bill and given back on a credit note, so both queries name both."""
    for sql in (_TAX_BY_CUSTOMER_SQL, _TAX_BY_MONTH_SQL):
        assert "invoices" in sql
        assert "credit_notes" in sql
        assert "void" in sql


def test_the_cash_queries_carry_the_tax_queries() -> None:
    """The class the reports call still answers the tax statements after the move."""
    assert issubclass(CashQueries, TaxQueries)
    assert hasattr(CashQueries, "tax_by_customer")
    assert hasattr(CashQueries, "tax_by_month")
