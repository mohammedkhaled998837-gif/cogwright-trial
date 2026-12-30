"""Re-making a bill's terms: who may, and what refuses."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock, from_iso
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_the_due_date_moves_from_the_day_the_bill_was_issued(shop: Workshop) -> None:
    """A term is days from issue, so the new date is worked out from the issue date, not today."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")

    moved = shop.billing.move_due_date(invoice.number, actor="ops", days=45)

    issued = from_iso(str(invoice.issued_at))
    assert from_iso(str(moved.due_at)) == issued + timedelta(days=45)


def test_a_settled_bill_keeps_its_terms(shop: Workshop) -> None:
    """A bill paid on its old terms cannot be told afterwards that it was due later."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.outstanding)

    with pytest.raises(RuleViolationError, match="settled bill"):
        shop.billing.move_due_date(invoice.number, actor="ops", days=45)


def test_a_term_of_no_days_is_refused(shop: Workshop) -> None:
    """A bill due the day it was issued is not a term, it is a demand."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")

    with pytest.raises(ValidationError, match="at least one"):
        shop.billing.move_due_date(invoice.number, actor="ops", days=0)
