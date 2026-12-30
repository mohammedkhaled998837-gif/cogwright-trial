"""The book reports: the balances, the ageing and what came back."""

from __future__ import annotations

from cogwright.domain.reports_money import MoneyReports
from cogwright.domain.reports_money_book import BookReports


def test_the_money_reports_carry_the_book_reports() -> None:
    """The composed service still answers the balance reads after the move."""
    assert issubclass(MoneyReports, BookReports)
    for name in ("book", "book_by_month", "receivables", "aging_board", "recovered_by_age"):
        assert hasattr(MoneyReports, name)


def test_the_book_module_does_not_carry_the_revenue_reads() -> None:
    """Revenue answers what was earned over a window; the book answers what is owed today."""
    assert not hasattr(BookReports, "revenue_by_month")
    assert hasattr(MoneyReports, "revenue_by_month")
