"""The chase mixin on its own: the notices and the credit behind them."""

from __future__ import annotations

import pytest

from cogwright.domain.reports_chases_domain import ChaseReports
from cogwright.domain.reports_money import MoneyReports
from cogwright.specs.clock import FixedClock
from cogwright.store.database import Database


def test_the_money_book_is_a_chase_report(database: Database, clock: FixedClock) -> None:
    """The chasing family is mixed in, so the book answers the notice questions."""
    reports = MoneyReports(database, clock, "USD")
    assert isinstance(reports, ChaseReports)
    assert callable(reports.chases_by_customer)
    assert callable(reports.credit_positions)


def test_an_empty_book_has_nothing_to_chase(database: Database, clock: FixedClock) -> None:
    """A shop that never sent a notice reads an empty list, not an error."""
    reports = MoneyReports(database, clock, "USD")
    assert reports.collections_by_month(since="2026-01-01", until="2026-04-01") == []
    assert reports.chases_by_site(since="2026-01-01", until="2026-04-01") == []
    assert reports.chases_by_quarter(since="2026-01-01", until="2026-04-01") == []


def test_no_account_has_credit_here(database: Database, clock: FixedClock) -> None:
    """Credit is read per account, and there are none yet."""
    reports = MoneyReports(database, clock, "USD")
    assert reports.credit_positions() == []
    assert reports.credit_bands() == []


def test_the_band_order_names_the_worst_first(database: Database, clock: FixedClock) -> None:
    """The order the bands are read in is fixed, so two runs cannot disagree."""
    from cogwright.domain.reports_chases_domain import CREDIT_BAND_ORDER

    worst = min(CREDIT_BAND_ORDER.items(), key=lambda item: item[1])[0]
    assert "over" in worst


def test_a_backwards_window_is_refused(database: Database, clock: FixedClock) -> None:
    reports = MoneyReports(database, clock, "USD")
    with pytest.raises(Exception) as failure:
        reports.chases_by_site(since="2026-04-01", until="2026-03-01")
    assert "window ends before it starts" in str(failure.value)
