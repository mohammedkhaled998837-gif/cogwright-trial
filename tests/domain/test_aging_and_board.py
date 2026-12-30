"""The ageing report and the collections board have to describe the same debt.

One totals buckets, the other names invoices, and a shop reads them in that order: the
report tells it how much is late, the board tells it who to ring. If they disagree the
shop rings the wrong customer, so they are compared on the same data here.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.collections import CollectionsService, Receivable
from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _board(shop: Workshop, days: int) -> list[Receivable]:
    moment = shop.clock.now() + timedelta(days=days)
    service = CollectionsService(
        shop.database, FixedClock(moment), AuditTrail(shop.database, shop.clock)
    )
    return service.board()


def _report(shop: Workshop, days: int) -> dict[str, tuple[int, Money]]:
    moment = shop.clock.now() + timedelta(days=days)
    rows = ReportService(shop.database, FixedClock(moment), "USD").receivables()
    return {row.bucket: (row.invoices, row.outstanding) for row in rows}


@pytest.mark.parametrize("days", [1, 10, 31, 45, 61, 91, 200])
def test_the_report_and_the_board_bucket_the_same_debt(shop: Workshop, days: int) -> None:
    shop.billing.invoice(shop.released(), actor="ops")

    board = _board(shop, days)
    report = _report(shop, days)

    assert len(board) == 1
    row = board[0]
    assert report[row.bucket][0] == 1
    assert report[row.bucket][1] == row.outstanding
    assert sum(count for count, _ in report.values()) == len(board)


def test_the_board_and_the_report_agree_on_how_late_an_invoice_is(shop: Workshop) -> None:
    """A day is a day: the report's bucket and the board's count come from one rule."""
    shop.billing.invoice(shop.released(), actor="ops")
    for days in (0, 1, 30, 31, 90, 91):
        board = _board(shop, days)
        report = _report(shop, days)
        assert report[board[0].bucket][1] == board[0].outstanding, days


def test_the_report_can_be_asked_about_a_past_day(shop: Workshop) -> None:
    """The board has taken a date since it existed; the ageing report takes one now."""
    from datetime import datetime, timezone

    shop.billing.invoice(shop.released(), actor="ops")
    moment = shop.clock.now() + timedelta(days=45)
    rows = ReportService(shop.database, shop.clock, "USD").receivables(as_of=moment)

    assert len(rows) == 1
    # Issued with 30-day terms, so 45 days on is 15 days late.
    assert rows[0].bucket == "1-30"
    assert rows[0].bucket == _board(shop, 45)[0].bucket
    assert datetime.now(timezone.utc) > moment  # the date is in the past, not "now"
