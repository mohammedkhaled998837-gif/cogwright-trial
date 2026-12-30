"""A statement's days are the shop's days, not the UTC days the rows are stored with."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from tests.workshop import Workshop

from cogwright.domain.statements import StatementService
from cogwright.specs.clock import FixedClock
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_payment_late_at_night_belongs_to_the_next_day_in_cairo(shop: Workshop) -> None:
    """Money taken at ten past midnight in Cairo is stored on the day before in UTC; a statement
    that ends on the UTC day would drop it from the shop's next day and keep it in the old one."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    paid_at = datetime(2026, 3, 4, 22, 10, tzinfo=timezone.utc)
    shop.database.execute(
        "UPDATE invoice_payments SET paid_at = ? WHERE invoice_id = ?",
        (paid_at.strftime("%Y-%m-%dT%H:%M:%S.000Z"), invoice.id),
    )
    cairo = StatementService(shop.database, FixedClock(paid_at, "Africa/Cairo"), "USD")
    customer = shop.customers.by_code("ACME")

    to_the_fourth = cairo.statement(customer.id, until="2026-03-05")
    to_the_third = cairo.statement(customer.id, until="2026-03-04")

    assert to_the_fourth.lines, "the payment is on the fifth in Cairo and must be in this statement"
    assert not to_the_third.lines
