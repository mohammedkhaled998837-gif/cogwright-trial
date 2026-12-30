"""The book reads, apart from the close that adds up a period."""

from __future__ import annotations

from cogwright.domain.reports_book import BookReads
from cogwright.domain.reports_close import CloseReports


def test_the_close_reports_carry_the_book_reads() -> None:
    """The composed report still answers the account, month and site reads."""
    assert issubclass(CloseReports, BookReads)
    for name in ("customer_scorecards", "accounts_by_month", "work_by_site", "book_by_site"):
        assert hasattr(CloseReports, name)


def test_the_close_keeps_the_period_reads() -> None:
    """A period is added up by the close; the book only says whose money it is."""
    assert not hasattr(BookReads, "close_by_month")
    assert hasattr(CloseReports, "close_by_quarter")
