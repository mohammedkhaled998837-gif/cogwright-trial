"""The refund mixin on its own: what was paid back, and why."""

from __future__ import annotations

import pytest

from cogwright.domain.reports_cash import CashReports
from cogwright.domain.reports_refunds import RefundReports
from cogwright.specs.clock import FixedClock
from cogwright.store.database import Database


def test_the_cash_book_is_a_refund_report(database: Database, clock: FixedClock) -> None:
    """The refund family is mixed in, so the cash book answers the refund questions."""
    reports = CashReports(database, clock, "USD")
    assert isinstance(reports, RefundReports)
    assert callable(reports.refunds)
    assert callable(reports.refunds_by_reason)


def test_an_empty_book_has_nothing_to_refund(database: Database, clock: FixedClock) -> None:
    reports = CashReports(database, clock, "USD")
    assert reports.refunds(since="2026-01-01", until="2026-04-01") == []
    assert reports.refunds_by_month(since="2026-01-01", until="2026-04-01") == []
    assert reports.refunds_by_site(since="2026-01-01", until="2026-04-01") == []


def test_a_backwards_window_is_refused(database: Database, clock: FixedClock) -> None:
    reports = CashReports(database, clock, "USD")
    with pytest.raises(Exception) as failure:
        reports.refunds(since="2026-04-01", until="2026-03-01")
    assert "window ends before it starts" in str(failure.value)
