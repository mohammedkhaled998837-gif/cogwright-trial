"""Voiding, crediting and refunding an invoice.

The three ways a bill stops standing are one subject, and each of them changes what the
customer owes without changing what was charged. They live here so the invoice module can
stay about issuing a bill and taking the money.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from cogwright.domain.corrections import adjustment_commands, reduction_commands
from cogwright.domain.postings import posting_stamp
from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import MoneyError, RuleViolationError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import (
    CREDIT_NOTE_PREFIX,
    Invoice,
)

if TYPE_CHECKING:  # pragma: no cover - the annotation only
    from cogwright.domain.invoicing import InvoicingService

INVOICE_ENTITY = "invoice"


def refuse_a_void(service: InvoicingService, invoice: Invoice) -> None:
    """Every reason a bill cannot be voided, in one place.

    The preview and the write both come through here, so a preview can never promise a void the
    write would refuse.
    """
    if invoice.state is InvoiceState.VOID:
        raise RuleViolationError(
            "that invoice is already void. Run cogwright billing invoices", number=invoice.number
        )
    if invoice.paid.minor > 0:
        raise RuleViolationError(
            "an invoice with payments cannot be voided. For a reduction, credit it instead. "
            f"Run {adjustment_commands(invoice)}",
            number=invoice.number,
            paid=invoice.paid.render(),
        )
    if invoice._credited.minor > 0:
        # A credit note is a document the customer has: voiding the bill would leave the note
        # pointing at something that no longer exists, and the tax report counting tax given
        # back on a bill that was never charged.
        raise RuleViolationError(
            f"an invoice with credit notes cannot be voided. Run {adjustment_commands(invoice)}",
            number=invoice.number,
            credited=invoice._credited.render(),
        )
    if invoice._written_off.minor > 0:
        # A written-off bill is closed by a decision, not by a mistake: voiding it would take the
        # charge off the books while the write-off rows stayed, and the two would disagree about
        # what the shop gave up on.
        raise RuleViolationError(
            "an invoice with a write-off cannot be voided. Run cogwright report write-offs",
            number=invoice.number,
            written_off=invoice._written_off.render(),
        )

    # A full refund can return the parent to "issued". Do not orphan its supplements.
    linked = service.database.scalar(
        """SELECT i.number FROM invoices i JOIN audit_log a
             ON a.entity='invoice' AND a.entity_id=i.id AND a.action='invoice.issue'
           WHERE i.work_order_id=? AND i.state<>'void'
             AND json_extract(a.payload,'$.original_invoice_id')=? LIMIT 1""",
        (invoice.work_order_id, invoice.id),
    )
    if linked:
        raise RuleViolationError(
            f"Supplement {linked} still refers to this invoice. "
            f"Run {adjustment_commands(service._invoices.by_number(str(linked)))}"
        )


def void(service: InvoicingService, invoice_number: str, *, actor: str) -> Invoice:
    """Void an unpaid invoice."""
    actor = service.require_actor(actor)
    with service.database.transaction():
        invoice = service._invoices.by_number(invoice_number)
        refuse_a_void(service, invoice)
        stamp = posting_stamp(service.database, service.clock)
        updated = service._invoices.save(
            replace(invoice, state=InvoiceState.VOID, updated_at=stamp)
        )
        service.database.execute(
            "UPDATE invoices SET voided_at = ? WHERE id = ?", (stamp, invoice.id)
        )
        service._release_for_rebilling(invoice.work_order_id, stamp)
        service.record(
            actor=actor,
            action="invoice.void",
            entity=INVOICE_ENTITY,
            entity_id=invoice.id,
            payload={"number": invoice.number},
        )
    return updated


def credit(
    service: InvoicingService, invoice_number: str, *, actor: str, amount: Money, reason: str
) -> Invoice:
    """Credit part or all of an invoice, and record why.

    A credit note is what the void rule points at when an invoice has already been
    paid against: the customer keeps the document, the money owed comes down, and
    the reason is written down while someone still remembers it.
    """
    actor = service.require_actor(actor)
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("a credit note needs a reason")
    with service.database.transaction():
        invoice = service._invoices.by_number(invoice_number)
        _credit_amount(invoice, amount)
        credited = invoice._credited + amount
        state = invoice.state
        if invoice.settled_by(invoice.paid, credited):
            # Credits alone close the invoice; a payment that got there first keeps it paid.
            state = InvoiceState.PAID if invoice.paid.minor > 0 else InvoiceState.CREDITED
        stamp = posting_stamp(service.database, service.clock)
        updated = service._invoices.save(
            replace(invoice, credited=credited, state=state, updated_at=stamp)
        )
        service._invoices.add_credit_note(
            note_id=new_id(CREDIT_NOTE_PREFIX),
            invoice_id=invoice.id,
            amount=amount,
            tax=_tax_share(invoice, amount),
            reason=reason,
            actor=actor,
            credited_at=stamp,
        )
        service.record(
            actor=actor,
            action="invoice.credit",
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
class CreditPreview:
    """What a credit note would do, before it is issued."""

    number: str
    currency: str
    outstanding_before: Money
    credited_before: Money
    crediting: Money
    tax_share: Money
    outstanding_after: Money


def preview_credit(
    service: InvoicingService, invoice_number: str, *, amount: Money
) -> CreditPreview:
    """The effect of a credit note, through the same checks the credit itself applies."""
    invoice = service._invoices.by_number(invoice_number)
    _credit_amount(invoice, amount)
    return CreditPreview(
        number=invoice.number,
        currency=invoice.currency,
        outstanding_before=invoice.outstanding,
        credited_before=invoice._credited,
        crediting=amount,
        tax_share=_tax_share(invoice, amount),
        outstanding_after=invoice.outstanding - amount,
    )


def _credit_amount(invoice: Invoice, amount: Money) -> Money:
    """The amount a credit note would take off this invoice, with every refusal applied."""
    if invoice.state is InvoiceState.VOID:
        raise RuleViolationError(
            "a void invoice cannot be credited. Run cogwright billing invoices",
            number=invoice.number,
        )
    if amount.currency != invoice.currency:
        raise MoneyError(
            "the credit must be in the invoice currency",
            invoice=invoice.currency,
            credit=amount.currency,
        )
    if amount.minor <= 0:
        # The write checked this and the preview did not, so a preview promised a credit note
        # for nothing. The rule lives with the rest of the credit rules now, and both paths
        # come through here.
        raise MoneyError("a credit note must be a positive amount")
    creditable = invoice.outstanding
    if amount.minor > creditable.minor:
        hint = reduction_commands(invoice, amount)
        raise RuleViolationError(
            f"the credit is larger than what the customer still owes. {hint}",
            number=invoice.number,
            creditable=creditable.render(),
            credit=amount.render(),
        )
    return amount


def _tax_share(invoice: Invoice, amount: Money) -> Money:
    """The part of a credit note that is tax, in the invoice's own proportion.

    A credit note reverses a slice of the bill, and a slice of a bill carries its tax in
    the same proportion. Rounding each slice on its own loses a minor unit here and there,
    so a bill credited in ten pieces gives back a fraction less tax than it charged and no
    report explains the difference. The share is the difference between the tax on
    everything credited so far and the tax on everything credited before this note, which
    makes the last note absorb the rounding and the total exact.
    """
    if invoice.total.minor == 0:
        return Money.zero(invoice.currency)
    before = round(invoice._credited.minor * invoice.tax.minor / invoice.total.minor)
    after = round(
        (invoice._credited.minor + amount.minor) * invoice.tax.minor / invoice.total.minor
    )
    return Money(after - before, invoice.currency)
