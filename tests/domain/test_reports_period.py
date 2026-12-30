"""The period reads: one figure, grouped three ways."""

from __future__ import annotations

from cogwright.domain.reports_close import CloseReports
from cogwright.domain.reports_period import PeriodReports


def test_the_close_reports_carry_the_period_reads() -> None:
    """The composed report still answers the month, quarter and site closes."""
    assert issubclass(CloseReports, PeriodReports)
    for name in ("close_by_month", "close_by_quarter", "close_by_site"):
        assert hasattr(CloseReports, name)


def test_the_period_module_does_not_carry_the_book_reads() -> None:
    """A period is added up; whose money it is belongs to the book reads."""
    assert not hasattr(PeriodReports, "customer_scorecards")
    assert hasattr(CloseReports, "customer_scorecards")
