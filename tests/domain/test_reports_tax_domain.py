"""The tax reports: charged, credited back, and the period they are paid over."""

from __future__ import annotations

from cogwright.domain.reports_cash import CashReports
from cogwright.domain.reports_tax import TaxReports


def test_the_cash_reports_carry_the_tax_reports() -> None:
    """The composed report still answers both tax reads after the move."""
    assert issubclass(CashReports, TaxReports)
    assert hasattr(CashReports, "tax_periods")
    assert hasattr(CashReports, "tax_by_customer")


def test_tax_is_not_read_off_the_cash_movement() -> None:
    """Tax is due on the bill's date, so its reads live apart from the money-moved ones."""
    assert not hasattr(TaxReports, "cash_by_month")
    assert hasattr(CashReports, "cash_totals")
