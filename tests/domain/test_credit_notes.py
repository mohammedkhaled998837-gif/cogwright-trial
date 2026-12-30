"""Credit notes: the way an invoice that has been paid against comes down."""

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


def _invoiced(shop: Workshop) -> str:
    order_id = shop.released()
    return shop.billing.invoice(order_id, actor="ops").number


def test_a_credit_note_reduces_what_is_owed(shop: Workshop) -> None:
    number = _invoiced(shop)
    credited = shop.billing.credit(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="wrong part fitted"
    )
    assert credited.credited == Money(2538)
    assert credited.outstanding == Money(10000)
    assert credited.state is InvoiceState.ISSUED
    assert credited.to_json()["credited"]["rendered"] == "25.38"


def test_crediting_the_whole_invoice_marks_it_credited(shop: Workshop) -> None:
    number = _invoiced(shop)
    credited = shop.billing.credit(
        number, actor="manager", amount=Money.parse("125.38", "USD"), reason="job redone free"
    )
    assert credited.state is InvoiceState.CREDITED
    assert credited.outstanding == Money.zero("USD")


def test_credit_notes_add_up_until_the_invoice_is_spent(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.credit(number, actor="manager", amount=Money.parse("20.00", "USD"), reason="first")
    with pytest.raises(
        RuleViolationError, match="larger than what the customer still owes"
    ) as raised:
        shop.billing.credit(
            number, actor="manager", amount=Money.parse("110.00", "USD"), reason="second"
        )
    assert raised.value.context["creditable"] == "105.38"
    final = shop.billing.credit(
        number, actor="manager", amount=Money.parse("105.38", "USD"), reason="second"
    )
    assert final.state is InvoiceState.CREDITED


def test_an_invoice_already_fully_credited_cannot_be_credited_again(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("125.38", "USD"), reason="job redone free"
    )
    with pytest.raises(RuleViolationError, match="larger than what the customer still owes"):
        shop.billing.credit(
            number, actor="manager", amount=Money.parse("1.00", "USD"), reason="again"
        )


def test_a_void_invoice_cannot_be_credited(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.void(number, actor="ops")
    with pytest.raises(RuleViolationError, match="void invoice cannot be credited"):
        shop.billing.credit(
            number, actor="manager", amount=Money.parse("1.00", "USD"), reason="wrong"
        )


def test_a_credit_note_needs_a_reason_and_a_positive_amount(shop: Workshop) -> None:
    number = _invoiced(shop)
    with pytest.raises(ValidationError, match="needs a reason"):
        shop.billing.credit(
            number, actor="manager", amount=Money.parse("1.00", "USD"), reason="   "
        )
    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.credit(number, actor="manager", amount=Money.zero("USD"), reason="nothing")


def test_a_credit_in_another_currency_is_refused(shop: Workshop) -> None:
    number = _invoiced(shop)
    with pytest.raises(MoneyError, match="invoice currency"):
        shop.billing.credit(
            number, actor="manager", amount=Money.parse("1.00", "EUR"), reason="wrong"
        )


def test_a_payment_cannot_exceed_what_the_credit_left(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="wrong part"
    )
    with pytest.raises(RuleViolationError, match="larger than the outstanding"):
        shop.billing.pay(number, actor="ops", amount=Money.parse("100.01", "USD"))
    paid = shop.billing.pay(number, actor="ops", amount=Money.parse("100.00", "USD"))
    assert paid.state is InvoiceState.PAID
    assert paid.outstanding == Money.zero("USD")


def test_a_credit_note_is_written_into_the_audit_trail(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("10.00", "USD"), reason="goodwill"
    )
    entries = AuditTrail(shop.database, shop.clock).history(entity="invoice", entity_id=invoice.id)
    assert next(entry.action for entry in entries) == "invoice.credit"
    assert entries[0].payload == {
        "number": number,
        "amount": "10.00",
        "reason": "goodwill",
        "outstanding": "115.38",
    }


def test_a_credit_note_shows_on_the_statement_as_a_credit(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("10.00", "USD"), reason="goodwill"
    )
    statement = StatementService(
        shop.database, shop.clock, AuditTrail(shop.database, shop.clock)
    ).statement(shop.customers.by_code("ACME").id)
    assert [line.kind for line in statement.lines] == ["invoice", "credit"]
    assert statement.lines[1].credit == Money(1000)
    assert statement.lines[1].balance == Money(11538)
    assert statement.outstanding == Money(11538)


def test_the_tax_on_every_note_adds_up_to_the_tax_on_the_bill(
    shop: Workshop, database: Database
) -> None:
    """Crediting a bill in pieces must give back exactly the tax the bill charged.

    Each note's tax was rounded on its own amount, so a bill credited in many small
    pieces gave back a few minor units less tax than it took - a residue nobody could see
    and no report explained.
    """
    number = shop.billing.invoice(shop.released(), actor="ops").number
    total = shop.billing.invoice_by_number(number).total
    piece = Money(total.minor // 10, "USD")
    for _ in range(9):
        shop.billing.credit(number, actor="ops", amount=piece, reason="split credit")
    rest = shop.billing.invoice_by_number(number).outstanding
    shop.billing.credit(number, actor="ops", amount=rest, reason="last piece")

    charged = shop.billing.invoice_by_number(number).tax.minor
    given_back = database.scalar("SELECT sum(tax_minor) FROM credit_notes")

    assert int(given_back or 0) == charged
