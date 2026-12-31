"""Paying money back and writing a debt off: the two ways a settled bill gives way.

A credit note changes what the customer owes; a refund moves money, and a write-off gives up on
collecting it. They sit together here because all three end on the same question, which is how
much of the bill is still standing, and because they share the amount checks that answer it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from cogwright.domain.invoicing_credits import INVOICE_ENTITY
from cogwright.domain.postings import posting_stamp
from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import MoneyError, RuleViolationError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import (
    REFUND_PREFIX,
    WRITE_OFF_PREFIX,
    Invoice,
)

if TYPE_CHECKING:  # pragma: no cover - the annotation only
    from cogwright.domain.invoicing import InvoicingService


@dataclass
class RefundPreview:
    """What paying money back would do, before it is paid."""

    number: str
    currency: str
    paid_before: Money
    refunding: Money
    paid_after: Money
    outstanding_after: Money


def preview_refund(
    service: InvoicingService, invoice_number: str, *, amount: Money
) -> RefundPreview:
    """The effect of paying money back, through the same checks the refund applies."""
    invoice = service._invoices.by_number(invoice_number)
    _refund_amount(invoice, amount)
    return RefundPreview(
        number=invoice.number,
        currency=invoice.currency,
        paid_before=invoice.paid,
        refunding=amount,
        paid_after=invoice.paid - amount,
        outstanding_after=invoice.outstanding + amount,
    )


def _refund_amount(invoice: Invoice, amount: Money) -> Money:
    """The amount a refund would pay back, with every refusal applied."""
    if invoice.state is InvoiceState.VOID:
        raise RuleViolationError("a void invoice cannot be refunded", number=invoice.number)
    if amount.currency != invoice.currency:
        raise MoneyError(
            "the refund must be in the invoice currency",
            invoice=invoice.currency,
            refund=amount.currency,
        )
    if amount.minor <= 0:
        raise MoneyError("a refund must be a positive amount")
    if amount.minor > invoice.paid.minor:
        raise RuleViolationError(
            "the refund is larger than what was paid",
            number=invoice.number,
            paid=invoice.paid.render(),
            refund=amount.render(),
        )
    return amount


def refund(
    service: InvoicingService, invoice_number: str, *, actor: str, amount: Money, reason: str
) -> Invoice:
    """Pay money back against an invoice, and record why.

    A credit note on a bill the customer has already settled is not a discount, it
    is money the shop owes back. The refund is what moves it, so the credit can
    follow once there is something left owing to credit.
    """
    actor = service.require_actor(actor)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("a refund needs a reason")
    if amount.minor <= 0:
        raise MoneyError("a refund must be a positive amount")
    with service.database.transaction():
        invoice = service._invoices.by_number(invoice_number)
        _refund_amount(invoice, amount)
        paid = invoice.paid - amount
        settled = invoice.settled_by(paid, invoice._credited)
        if settled:
            state = InvoiceState.PAID
        elif paid.minor > 0:
            state = InvoiceState.PART_PAID
        else:
            state = InvoiceState.ISSUED
        stamp = posting_stamp(service.database, service.clock)
        updated = service._invoices.save(replace(invoice, paid=paid, state=state, updated_at=stamp))
        service._invoices.add_refund(
            refund_id=new_id(REFUND_PREFIX),
            invoice_id=invoice.id,
            amount=amount,
            reason=reason,
            actor=actor,
            refunded_at=stamp,
        )
        service.record(
            actor=actor,
            action="invoice.refund",
            entity=INVOICE_ENTITY,
            entity_id=invoice.id,
            payload={
                "number": invoice.number,
                "amount": amount.render(),
                "reason": reason,
                "outstanding": updated.outstanding.render(),
            },
        )
    return updated


@dataclass(frozen=True)
class WriteOffPreview:
    """What a write-off would do, before it is done."""

    number: str
    currency: str
    outstanding_before: Money
    written_off_before: Money
    giving_up: Money
    outstanding_after: Money


def preview_write_off(
    service: InvoicingService,
    invoice_number: str,
    *,
    amount: Money | None = None,
) -> WriteOffPreview:
    """The effect of a write-off, computed by the same rule the write itself uses.

    An operator about to give up on money should see the balance it leaves behind before it is
    recorded, and the preview must not be a second rule: it takes the same checks and the same
    arithmetic, and only skips the write.
    """
    invoice = service._invoices.by_number(invoice_number)
    give_up = _write_off_amount(invoice, amount)
    return WriteOffPreview(
        number=invoice.number,
        currency=invoice.currency,
        outstanding_before=invoice.outstanding,
        written_off_before=invoice._written_off,
        giving_up=give_up,
        outstanding_after=invoice.outstanding - give_up,
    )


def _write_off_amount(invoice: Invoice, amount: Money | None) -> Money:
    """The amount a write-off would take off this invoice, with every refusal applied."""
    if invoice.state is InvoiceState.VOID:
        raise RuleViolationError("a void invoice cannot be written off", number=invoice.number)
    outstanding = invoice.outstanding
    if outstanding.minor == 0 and invoice._written_off.minor > 0:
        raise RuleViolationError(
            "that invoice has already been written off",
            number=invoice.number,
            written_off=invoice._written_off.render(),
        )
    give_up = outstanding if amount is None else amount
    if give_up.currency != invoice.currency:
        raise MoneyError(
            "the write-off must be in the invoice currency",
            invoice=invoice.currency,
            write_off=give_up.currency,
        )
    if give_up.minor <= 0:
        raise MoneyError("a write-off must be a positive amount")
    if give_up.minor > outstanding.minor:
        raise RuleViolationError(
            "the write-off is larger than what is owed",
            number=invoice.number,
            outstanding=outstanding.render(),
            write_off=give_up.render(),
        )
    return give_up


def write_off(
    service: InvoicingService,
    invoice_number: str,
    *,
    actor: str,
    reason: str,
    amount: Money | None = None,
) -> Invoice:
    """Give up on money the shop has stopped expecting, and say why.

    A bad debt used to sit in the receivables for ever: the customer was never going to pay,
    nobody was going to chase it, and every report went on counting it as owed. A write-off is
    the record that closes it. The amount comes off what is owed beside payments and credit
    notes, so the reports that ask what a customer owes need no second rule.
    """
    actor = service.require_actor(actor)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("writing off money needs a reason")
    with service.database.transaction():
        invoice = service._invoices.by_number(invoice_number)
        give_up = _write_off_amount(invoice, amount)
        stamp = posting_stamp(service.database, service.clock)
        updated = service._invoices.save(
            replace(
                invoice,
                written_off=invoice._written_off + give_up,
                updated_at=stamp,
            )
        )
        service._invoices.add_write_off(
            write_off_id=new_id(WRITE_OFF_PREFIX),
            invoice_id=invoice.id,
            amount=give_up,
            reason=reason,
            actor=actor,
            written_off_at=stamp,
        )
        service.record(
            actor=actor,
            action="invoice.write_off",
            entity=INVOICE_ENTITY,
            entity_id=invoice.id,
            payload={
                "number": invoice.number,
                "amount": give_up.render(),
                "reason": reason,
                "outstanding": updated.outstanding.render(),
            },
        )
    return updated
