"""Invoicing: what the customer is charged, and what has been paid.

The invoice side of the money chain, kept apart from booking the work: an invoice
follows a released unit and an accepted quotation, can be paid in parts, and can be
voided only while nothing has been paid against it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

from cogwright.domain import invoicing_credits, invoicing_refunds
from cogwright.domain.base import Service
from cogwright.domain.invoicing_payments import PaymentReports
from cogwright.domain.postings import posting_stamp, require_open
from cogwright.specs.clock import Clock, day_of, from_iso, to_iso
from cogwright.specs.enums import InvoiceState, PaymentTerms, QuotationState, WorkOrderState
from cogwright.specs.errors import (
    ConflictError,
    RuleViolationError,
    ValidationError,
)
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import (
    INVOICE_PREFIX,
    Invoice,
    Quotation,
)
from cogwright.specs.records.parties import Customer
from cogwright.specs.records.work import WorkOrder
from cogwright.store.audit import AuditTrail
from cogwright.store.billing import QuotationRepository
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository
from cogwright.store.workorders import SequenceRepository, WorkOrderRepository

INVOICE_ENTITY = "invoice"

#: How many days a customer has to pay, per terms code.
TERM_DAYS: dict[PaymentTerms, int] = {
    PaymentTerms.DUE_ON_RECEIPT: 0,
    PaymentTerms.NET_15: 15,
    PaymentTerms.NET_30: 30,
    PaymentTerms.NET_45: 45,
    PaymentTerms.NET_60: 60,
}


@dataclass(frozen=True)
class VoidPreview:
    """What voiding a bill would clear, and the job it puts back on the bench."""

    number: str
    state: str
    outstanding: Money
    work_order_id: str

    def to_json(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "state": self.state,
            "outstanding": self.outstanding.to_json(),
            "work_order": self.work_order_id,
            "clears": self.outstanding.to_json(),
        }


@dataclass(frozen=True)
class InvoicePreview:
    """What an invoice would say, and what room the account has for it."""

    work_order_id: str
    customer_code: str
    currency: str
    subtotal: Money
    tax: Money
    total: Money
    due_on: str
    credit_limit: Money | None
    open_balance: Money

    @property
    def headroom_after(self) -> Money | None:
        """What the account would have left under its limit, if it has one."""
        if self.credit_limit is None:
            return None
        return Money(
            self.credit_limit.minor - self.open_balance.minor - self.total.minor, self.currency
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "work_order": self.work_order_id,
            "customer_code": self.customer_code,
            "currency": self.currency,
            "subtotal": self.subtotal.to_json(),
            "tax": self.tax.to_json(),
            "total": self.total.to_json(),
            "due_on": self.due_on,
            "credit_limit": None if self.credit_limit is None else self.credit_limit.to_json(),
            "open_balance": self.open_balance.to_json(),
            "headroom_after": None
            if self.headroom_after is None
            else self.headroom_after.to_json(),
        }


class InvoicingService(PaymentReports, Service):
    """Issues invoices from accepted quotations, records payments and voids."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._orders = WorkOrderRepository(database)
        self._invoices = InvoiceRepository(database)
        self._quotations = QuotationRepository(database)
        self._customers = CustomerRepository(database)
        self._sequences = SequenceRepository(database)

    def close_month(self, month: str, *, actor: str) -> None:
        """Seal a shop month in the same transaction as its audit entry."""
        actor = self.require_actor(actor)
        try:
            first = date.fromisoformat(month + "-01")
        except ValueError as error:
            raise ValidationError("month must be YYYY-MM", month=month) from error
        if first.isoformat()[:7] != month or first > self.clock.today():
            raise ValidationError("expected a current or past month in YYYY-MM", month=month)
        with self.database.transaction():
            require_open(self.database, first)
            self.database.execute(
                "INSERT INTO closed_months(month, closed_at, actor) VALUES (?, ?, ?)",
                (month, self.stamp(), actor),
            )
            self.record(actor=actor, action="month.close", entity="month", entity_id=month)

    def invoice(self, work_order_id: str, *, actor: str, note: str = "") -> Invoice:
        """Bill the accepted quotation once the unit has been released."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order, quotation, customer = self._billable(work_order_id)
            stamp = posting_stamp(self.database, self.clock)
            sequence = self._sequences.next("invoice")
            chargeable = quotation.subtotal - quotation.discount - quotation.covered
            invoice = Invoice(
                id=new_id(INVOICE_PREFIX),
                number=_invoice_number(self.clock.now(), sequence),
                work_order_id=work_order_id,
                quotation_id=quotation.id,
                state=InvoiceState.ISSUED,
                subtotal=chargeable,
                tax=quotation.tax,
                total=quotation.total,
                paid=Money.zero(order.currency),
                issued_at=stamp,
                due_at=self._bill_due(quotation, stamp, customer.terms),
                note=note,
                created_at=stamp,
                updated_at=stamp,
            )
            self._invoices.add(invoice)
            self._orders.save(replace(order, state=WorkOrderState.INVOICED, updated_at=stamp))
            self.record(
                actor=actor,
                action="invoice.issue",
                entity=INVOICE_ENTITY,
                entity_id=invoice.id,
                payload={
                    "number": invoice.number,
                    "total": invoice.total.render(),
                    "due_at": invoice.due_at,
                },
            )
        return invoice

    def void(self, invoice_number: str, *, actor: str) -> Invoice:
        """Void an unpaid invoice."""
        return invoicing_credits.void(self, invoice_number, actor=actor)

    def void_preview(self, invoice_number: str) -> VoidPreview:
        """What voiding this bill would do, worked out without writing anything.

        The same refusals the write runs are checked first, so a preview cannot promise a void
        the write would turn down.
        """
        invoice = self._invoices.by_number(invoice_number)
        invoicing_credits.refuse_a_void(invoice)
        return VoidPreview(
            number=invoice.number,
            state=invoice.state.value,
            outstanding=invoice.outstanding,
            work_order_id=invoice.work_order_id,
        )

    def credit(self, invoice_number: str, *, actor: str, amount: Money, reason: str) -> Invoice:
        """Credit part or all of an invoice, and record why."""
        return invoicing_credits.credit(
            self, invoice_number, actor=actor, amount=amount, reason=reason
        )

    def refund(self, invoice_number: str, *, actor: str, amount: Money, reason: str) -> Invoice:
        """Pay money back against an invoice, and record why."""
        return invoicing_refunds.refund(
            self, invoice_number, actor=actor, amount=amount, reason=reason
        )

    def preview_write_off(
        self, invoice_number: str, *, amount: Money | None = None
    ) -> invoicing_refunds.WriteOffPreview:
        """What a write-off would do, without doing it."""
        return invoicing_refunds.preview_write_off(self, invoice_number, amount=amount)

    def preview_refund(
        self, invoice_number: str, *, amount: Money
    ) -> invoicing_refunds.RefundPreview:
        """What paying money back would do, without paying it."""
        return invoicing_refunds.preview_refund(self, invoice_number, amount=amount)

    def preview_credit(
        self, invoice_number: str, *, amount: Money
    ) -> invoicing_credits.CreditPreview:
        """What a credit note would do, without issuing it."""
        return invoicing_credits.preview_credit(self, invoice_number, amount=amount)

    def write_off(
        self,
        invoice_number: str,
        *,
        actor: str,
        reason: str,
        amount: Money | None = None,
    ) -> Invoice:
        """Give up on money the shop has stopped expecting, whole or in part."""
        return invoicing_refunds.write_off(
            self, invoice_number, actor=actor, reason=reason, amount=amount
        )

    def _billable(self, work_order_id: str) -> tuple[WorkOrder, Quotation, Customer]:
        """The job, the quotation to bill and the account, with every refusal applied.

        The preview and the write both come through here. They were two copies of the same
        four checks and the same choice of quotation, which is how a preview ends up promising
        an invoice the write refuses: one copy gets a rule and the other does not.
        """
        order = self._orders.get(work_order_id)
        if order.state is not WorkOrderState.RELEASED:
            raise RuleViolationError(
                "an invoice follows the release of the unit",
                work_order_id=work_order_id,
                state=order.state.value,
            )
        accepted = [
            quotation
            for quotation in self._quotations.list_for(work_order_id)
            if quotation.state is QuotationState.ACCEPTED
        ]
        if not accepted:
            raise ConflictError("no accepted quotation to invoice", work_order_id=work_order_id)
        quotation = accepted[-1]
        customer = self._customers.get(order.customer_id)
        self._require_credit_headroom(customer, quotation.total)
        return order, quotation, customer

    def invoice_preview(self, work_order_id: str) -> InvoicePreview:
        """What invoicing this job would produce, worked out without writing anything.

        The preview runs the same checks the write runs - the job released, a quotation
        accepted, the credit limit respected - so a preview cannot promise an invoice the
        write would refuse.
        """
        order, quotation, customer = self._billable(work_order_id)
        return InvoicePreview(
            work_order_id=work_order_id,
            customer_code=customer.code,
            currency=order.currency,
            subtotal=quotation.subtotal - quotation.discount - quotation.covered,
            tax=quotation.tax,
            total=quotation.total,
            due_on=day_of(
                from_iso(
                    self._bill_due(
                        quotation, posting_stamp(self.database, self.clock), customer.terms
                    )
                ),
                self.clock.zone,
            ).isoformat(),
            credit_limit=customer.credit_limit,
            open_balance=Money(self._invoices.open_balance(customer.id), order.currency),
        )

    def invoice_for(self, work_order_id: str) -> Invoice | None:
        return self._invoices.for_work_order(work_order_id)

    def invoices(
        self,
        *,
        state: InvoiceState | None = None,
        limit: int = 100,
        since: str | None = None,
        until: str | None = None,
        customer_code: str | None = None,
    ) -> list[Invoice]:
        """Invoices newest first, optionally in one state, one account and inside a window."""
        return self._invoices.list(
            state=state,
            limit=limit,
            since=since,
            until=until,
            customer_code=customer_code,
            zone=self.clock.zone,
        )

    def invoice_by_number(self, number: str) -> Invoice:
        return self._invoices.by_number(number)

    def _release_for_rebilling(self, work_order_id: str, stamp: str) -> None:
        """Put a voided job back to released, where it can be invoiced again.

        A voided invoice left the job sitting in invoiced for ever: it could not be
        re-invoiced because the graph says invoiced, and it could not be closed because
        the void invoice still carried a balance.
        """
        order = self._orders.get(work_order_id)
        if order.state is WorkOrderState.INVOICED:
            self._orders.save(replace(order, state=WorkOrderState.RELEASED, updated_at=stamp))

    def _require_credit_headroom(self, customer: Customer, total: Money) -> None:
        """Refuse an invoice that would take the account past its credit limit.

        A limit that is only checked when someone remembers to look is not a limit; the
        shop finds out when the account is already over it and the work is done.
        """
        limit = customer.credit_limit
        if limit is None:
            return
        open_minor = self._invoices.open_balance(customer.id)
        if open_minor + total.minor > limit.minor:
            raise RuleViolationError(
                "the invoice would take the account past its credit limit",
                customer=customer.code,
                limit=limit.render(),
                open_balance=Money(open_minor, limit.currency).render(),
                invoice_total=total.render(),
            )

    # -- internals --------------------------------------------------------

    def _bill_due(self, quotation: Quotation, stamp: str, terms: PaymentTerms) -> str:
        previous = self._invoices.for_work_order(quotation.work_order_id)
        if previous and previous.quotation_id == quotation.id and previous.due_at:
            return previous.due_at
        return self._due_date(stamp, terms)

    def _due_date(self, stamp: str, terms: PaymentTerms) -> str:
        issued = from_iso(stamp)
        days = TERM_DAYS[terms]
        return to_iso(issued + timedelta(days=days))


def _invoice_number(moment: datetime, sequence: int) -> str:
    return f"INV-{moment.year:04d}-{sequence:05d}"


__all__ = ["TERM_DAYS", "InvoicingService"]
