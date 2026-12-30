"""The ageing reports: the balance by account and by site."""

from __future__ import annotations

from cogwright.domain.reports_aging import AgingReports
from cogwright.domain.reports_cash import CashReports


def test_the_cash_reports_carry_the_ageing_reports() -> None:
    """The composed report still answers both ageing reads after the move."""
    assert issubclass(CashReports, AgingReports)
    assert hasattr(CashReports, "aging_by_customer")
    assert hasattr(CashReports, "aging_by_site")


def test_ageing_is_not_a_movement_read() -> None:
    """Ageing takes no window; the cash reads do, so they stayed behind."""
    assert not hasattr(AgingReports, "cash_by_month")
    assert hasattr(CashReports, "cash_by_month")
