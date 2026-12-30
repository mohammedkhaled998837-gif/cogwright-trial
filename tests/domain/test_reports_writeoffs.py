"""The write-off mixin on its own: the family the money book borrows."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from cogwright.domain.reports_money import MoneyReports
from cogwright.domain.reports_writeoffs import WriteOffReports
from cogwright.specs.clock import FixedClock
from cogwright.store.database import Database


def test_the_money_book_is_a_write_off_report(database: Database, clock: FixedClock) -> None:
    """The write-off family is mixed in, so the book answers the write-off questions."""
    reports = MoneyReports(database, clock, "USD")
    assert isinstance(reports, WriteOffReports)
    assert callable(reports.written_offs)
    assert callable(reports.write_off_net)


def test_a_window_that_runs_backwards_is_refused(database: Database, clock: FixedClock) -> None:
    """The mixin borrows the window check rather than repeating it."""
    reports = MoneyReports(database, clock, "USD")
    with pytest.raises(Exception) as failure:
        reports.written_offs(since="2026-04-01", until="2026-03-01")
    assert "window ends before it starts" in str(failure.value)


def test_the_write_off_totals_read_an_empty_book(database: Database, clock: FixedClock) -> None:
    """Nothing written off is an empty list, not an error."""
    reports = MoneyReports(database, clock, "USD")
    assert reports.written_off_totals() == []
    assert reports.written_offs(since="2026-01-01", until="2026-04-01") == []


def test_the_net_of_nothing_is_nothing(database: Database, clock: FixedClock) -> None:
    """The net board adds up to zero when the shop has not written anything off."""
    reports = MoneyReports(database, clock, "USD")
    rows = reports.write_off_net(since="2026-01-01", until="2026-04-01")
    assert sum(row.net.minor for row in rows) == 0


def test_the_ages_are_named_from_the_clock(database: Database, clock: FixedClock) -> None:
    """The ageing of written-off money is read as of a moment, not as of now()."""
    reports = MoneyReports(database, clock, "USD")
    assert reports.written_off_by_age(as_of=datetime(2026, 3, 4, tzinfo=timezone.utc)) == []
