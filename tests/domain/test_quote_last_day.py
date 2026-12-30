"""A quotation is good for its last day, not only up to the hour it was raised."""

from __future__ import annotations

from datetime import timedelta, timezone

import pytest
from tests.workshop import Workshop

from cogwright.domain.quoting import QuotingService
from cogwright.specs.clock import FixedClock, from_iso
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_an_order_placed_on_the_last_day_is_accepted(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """The offer was raised at five in the morning and good for thirty days, so the thirtieth day
    is a whole day: an order that afternoon is inside the offer."""
    order = shop.released()
    quoting = QuotingService(database, shop.clock, audit, quote_valid_days=30)
    quotation = quoting.issue_quotation(order, actor="ops")
    expires = from_iso(str(quotation.expires_at))
    afternoon = expires.replace(hour=17, minute=0)

    later = QuotingService(database, FixedClock(afternoon), audit, quote_valid_days=30)
    accepted = later.accept_quotation(order, actor="ops")

    assert accepted.state.value == "accepted"


def test_the_day_after_the_offer_is_refused(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """A day later is outside the offer, and the shop has to re-quote."""
    order = shop.released()
    quoting = QuotingService(database, shop.clock, audit, quote_valid_days=30)
    quotation = quoting.issue_quotation(order, actor="ops")
    expires = from_iso(str(quotation.expires_at))
    next_day = expires + timedelta(days=1)

    later = QuotingService(
        database, FixedClock(next_day.astimezone(timezone.utc)), audit, quote_valid_days=30
    )
    with pytest.raises(Exception, match="expired"):
        later.accept_quotation(order, actor="ops")
