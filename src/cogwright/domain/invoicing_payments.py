"""The payment side of invoicing: money arriving, and what it settles."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

from cogwright.specs.clock import Clock, from_iso, to_iso
from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import MoneyError, RuleViolationError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import (
    PAYMENT_PREFIX,
    RECOVERY_PREFIX,
    Invoice,
    PaymentPreview,
)
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository

#: The entity an invoice audit row is filed under.
INVOICE_ENTITY = "invoice"


class PaymentReports:
    """The payment reports, mixed into the invoicing service."""

    database: Database
    clock: Clock
    currency: str
    _invoices: InvoiceRepository
    require_actor: Callable[..., str]
    stamp: Callable[[], str]
    record: Callable[..., None]

    def move_due_date(self, invoice_number: str, *, actor: str, days: int) -> Invoice:
        """Move the day a bill falls due, on a bill that is still open.

        Terms are a promise about when the money is wanted, so they can be re-made while the
        bill is open and not after it is settled: a paid bill that says it was due in March
        when it was paid in February is a record that argues with itself.
        """
        actor = self.require_actor(actor)
        if days < 1:
            raise ValidationError("a term of days must be at least one", days=days)
        with self.database.transaction():
            invoice = self._invoices.by_number(invoice_number)
            if invoice.state is InvoiceState.VOID:
                raise RuleViolationError("a void bill has no terms", number=invoice.number)
            if invoice.outstanding.is_zero:
                raise RuleViolationError(
                    "a settled bill keeps the terms it was paid on", number=invoice.number
                )
            issued = from_iso(str(invoice.issued_at or self.stamp()))
            due = to_iso(issued + timedelta(days=days))
            updated = self._invoices.set_due_date(
                invoice_id=invoice.id, due_at=due, updated_at=self.stamp()
            )
            self.record(
                actor=actor,
                action="invoice.due_date",
                entity=INVOICE_ENTITY,
                entity_id=invoice.id,
                payload={"from": invoice.due_at, "to": due, "days": days},
            )
        return updated

    def pay(self, invoice_number: str, *, actor: str, amount: Money) -> Invoice:
        """Record a payment against an invoice, never beyond its total."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            invoice = self._invoices.by_number(invoice_number)
            recovered = self._payable(invoice, amount)
            # Money can arrive after the shop gave up on it. That is a recovery, not an
            # overpayment: the write-off comes down by what was recovered, so the invoice
            # never carries a paid total larger than what is left to pay.
            recovered = Money(
                min(max(amount.minor - invoice.outstanding.minor, 0), invoice._written_off.minor),
                invoice.currency,
            )
            paid = invoice.paid + amount
            written_off = invoice._written_off - recovered
            settled = invoice.settled_by(paid, invoice._credited)
            state = InvoiceState.PAID if settled else InvoiceState.PART_PAID
            stamp = self.stamp()
            updated = self._invoices.save(
                replace(
                    invoice,
                    paid=paid,
                    written_off=written_off,
                    state=state,
                    updated_at=stamp,
                )
            )
            payment_id = new_id(PAYMENT_PREFIX)
            self._invoices.add_payment(
                payment_id=payment_id,
                invoice_id=invoice.id,
                amount=amount,
                actor=actor,
                paid_at=stamp,
            )
            if recovered.minor > 0:
                self._invoices.add_recovery(
                    recovery_id=new_id(RECOVERY_PREFIX),
                    invoice_id=invoice.id,
                    payment_id=payment_id,
                    amount=recovered,
                    actor=actor,
                    recovered_at=stamp,
                )
            self.record(
                actor=actor,
                action="invoice.payment",
                entity=INVOICE_ENTITY,
                entity_id=invoice.id,
                payload={
                    "amount": amount.render(),
                    "paid": paid.render(),
                    "outstanding": updated.outstanding.render(),
                    "recovered": recovered.render(),
                },
            )
        return updated

    def preview_payment(self, invoice_number: str, *, amount: Money) -> PaymentPreview:
        """What a payment would leave on the invoice, without recording it."""
        invoice = self._invoices.by_number(invoice_number)
        recovered = self._payable(invoice, amount)
        return PaymentPreview(
            number=invoice.number,
            currency=invoice.currency,
            outstanding_before=invoice.outstanding,
            paying=amount,
            recovered=recovered,
            outstanding_after=invoice.outstanding - amount + recovered,
        )

    def _payable(self, invoice: Invoice, amount: Money) -> Money:
        """What a payment would recover from a written-off bill, with every refusal applied.

        The preview and the write both come through here: two copies of these five checks is
        how a preview ends up showing a payment the write refuses, or a recovery figure the
        write does not make.
        """
        if invoice.state in {InvoiceState.VOID, InvoiceState.CREDITED}:
            raise RuleViolationError(
                "that invoice cannot take a payment",
                number=invoice.number,
                state=invoice.state.value,
            )
        if amount.currency != invoice.currency:
            raise MoneyError(
                "the payment must be in the invoice currency",
                invoice=invoice.currency,
                payment=amount.currency,
            )
        if amount.minor <= 0:
            raise MoneyError("a payment must be a positive amount")
        if amount.minor > invoice.outstanding.minor + invoice._written_off.minor:
            raise RuleViolationError(
                "the payment is larger than the outstanding balance",
                outstanding=invoice.outstanding.render(),
                payment=amount.render(),
            )
        return Money(
            min(max(amount.minor - invoice.outstanding.minor, 0), invoice._written_off.minor),
            invoice.currency,
        )
