"""The credit rule is one rule: the preview and the write both refuse a credit of nothing."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import MoneyError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


def test_the_preview_and_the_write_refuse_a_credit_of_nothing(
    database: Database, clock: FixedClock
) -> None:
    """The write checked the amount and the preview did not, so the preview promised a no-op."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.preview_credit(invoice.number, amount=Money.zero("USD"))
    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.credit(
            invoice.number, actor="ops", amount=Money.zero("USD"), reason="goodwill"
        )


def test_both_paths_refuse_a_negative_credit(database: Database, clock: FixedClock) -> None:
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.preview_credit(invoice.number, amount=Money(-500, "USD"))
    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.credit(
            invoice.number, actor="ops", amount=Money(-500, "USD"), reason="goodwill"
        )


def test_a_credit_above_the_balance_is_refused_by_both_paths(
    database: Database, clock: FixedClock
) -> None:
    """The balance rule already lived in the shared helper, and this holds it there."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    too_much = Money(invoice.total.minor + 100, invoice.currency)

    with pytest.raises(Exception) as preview_failure:
        shop.billing.preview_credit(invoice.number, amount=too_much)
    with pytest.raises(Exception) as write_failure:
        shop.billing.credit(invoice.number, actor="ops", amount=too_much, reason="goodwill")
    assert "larger than what the customer still owes" in str(preview_failure.value)
    assert "larger than what the customer still owes" in str(write_failure.value)
