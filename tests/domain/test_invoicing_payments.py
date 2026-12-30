"""The payment mixin: the money arriving, on its own."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.invoicing import InvoicingService
from cogwright.domain.invoicing_payments import PaymentReports
from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import MoneyError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


def test_the_invoicing_service_is_a_payment_report(database: Database, clock: FixedClock) -> None:
    service = InvoicingService(database, clock, AuditTrail(database, clock))
    assert isinstance(service, PaymentReports)
    assert callable(service.pay)
    assert callable(service.preview_payment)


def test_a_payment_of_nothing_is_refused_by_both_paths(
    database: Database, clock: FixedClock
) -> None:
    """The rule lives in the mixin, so the preview and the write read the same one."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.preview_payment(invoice.number, amount=Money.zero("USD"))
    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.pay(invoice.number, actor="ops", amount=Money.zero("USD"))
