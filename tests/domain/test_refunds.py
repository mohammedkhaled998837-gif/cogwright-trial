"""Refunds: paying money back, and the credit note that becomes possible after one."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.statements import StatementService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import MoneyError, RuleViolationError, ValidationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _paid(shop: Workshop) -> str:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money.parse("125.38", "USD"))
    return number


def test_a_refund_takes_money_back_off_a_paid_invoice(shop: Workshop) -> None:
    number = _paid(shop)
    refunded = shop.billing.refund(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="overpaid by transfer"
    )
    assert refunded.paid == Money(10000)
    assert refunded.outstanding == Money(2538)
    assert refunded.state is InvoiceState.PART_PAID


def test_refunding_everything_puts_the_invoice_back_to_issued(shop: Workshop) -> None:
    number = _paid(shop)
    refunded = shop.billing.refund(
        number, actor="manager", amount=Money.parse("125.38", "USD"), reason="job cancelled"
    )
    assert refunded.paid == Money.zero("USD")
    assert refunded.state is InvoiceState.ISSUED


def test_a_refund_larger_than_what_was_paid_is_refused(shop: Workshop) -> None:
    number = _paid(shop)
    with pytest.raises(RuleViolationError, match="larger than what was paid") as raised:
        shop.billing.refund(
            number, actor="manager", amount=Money.parse("200.00", "USD"), reason="too much"
        )
    assert raised.value.context["paid"] == "125.38"


def test_a_refund_needs_a_reason_and_a_positive_amount(shop: Workshop) -> None:
    number = _paid(shop)
    with pytest.raises(ValidationError, match="needs a reason"):
        shop.billing.refund(number, actor="manager", amount=Money.parse("1.00", "USD"), reason="")
    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.refund(
            number, actor="manager", amount=Money.zero("USD"), reason="nothing back"
        )


def test_a_refund_in_another_currency_is_refused(shop: Workshop) -> None:
    number = _paid(shop)
    with pytest.raises(MoneyError, match="invoice currency"):
        shop.billing.refund(
            number, actor="manager", amount=Money.parse("1.00", "EUR"), reason="wrong"
        )


def test_a_void_invoice_cannot_be_refunded(shop: Workshop) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.void(number, actor="ops")
    with pytest.raises(RuleViolationError, match="void invoice cannot be refunded"):
        shop.billing.refund(
            number, actor="manager", amount=Money.parse("1.00", "USD"), reason="wrong"
        )


def test_a_credit_note_cannot_exceed_what_is_still_owed(shop: Workshop) -> None:
    number = _paid(shop)
    with pytest.raises(RuleViolationError, match="larger than what the customer still owes"):
        shop.billing.credit(
            number, actor="manager", amount=Money.parse("10.00", "USD"), reason="goodwill"
        )


def test_refund_then_credit_is_the_path_a_settled_invoice_takes(shop: Workshop) -> None:
    number = _paid(shop)
    shop.billing.refund(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="overpaid"
    )
    credited = shop.billing.credit(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="wrong part fitted"
    )
    assert credited.outstanding == Money.zero("USD")
    assert credited.paid == Money(10000)


def test_a_refund_is_audited_and_shown_on_the_statement(shop: Workshop) -> None:
    number = _paid(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.refund(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="overpaid"
    )
    trail = AuditTrail(shop.database, shop.clock)
    entries = trail.history(entity="invoice", entity_id=invoice.id)
    assert next(entry.action for entry in entries) == "invoice.refund"
    assert entries[0].payload["reason"] == "overpaid"
    statement = StatementService(shop.database, shop.clock, trail).statement(
        shop.customers.by_code("ACME").id
    )
    assert [line.kind for line in statement.lines] == ["invoice", "payment", "refund"]
    assert statement.lines[2].debit == Money(2538)
    assert statement.lines[2].balance == Money(2538)
    assert statement.outstanding == Money(2538)
