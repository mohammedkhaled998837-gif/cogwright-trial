"""The list of quotations about to expire agrees with the rule that says one is still open."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.quoting import QuotingService
from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock, from_iso
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_quotation_good_until_today_is_on_the_list_this_evening(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """One rule, two readers: the acceptance path honours the last day, so the list must show it."""
    order = shop.released()
    quoting = QuotingService(database, shop.clock, audit, quote_valid_days=30)
    quotation = quoting.issue_quotation(order, actor="ops")
    expires = from_iso(str(quotation.expires_at))
    evening = FixedClock(expires.replace(hour=17, minute=0))

    listed = ReportService(database, evening, "USD").open_quotations(days=0)

    assert len(listed) == 1
    assert listed[0].work_order.startswith("WO-")


def test_the_window_does_not_reach_past_its_last_day(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """A window of no days ends with today, so an offer good for another five days is not in it."""
    order = shop.released()
    quoting = QuotingService(database, shop.clock, audit, quote_valid_days=30)
    quotation = quoting.issue_quotation(order, actor="ops")
    expires = from_iso(str(quotation.expires_at))
    five_days_before = FixedClock(expires - timedelta(days=5))

    listed = ReportService(database, five_days_before, "USD").open_quotations(days=0)

    assert listed == []
