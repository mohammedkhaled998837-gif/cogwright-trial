"""Receipts: one payment from a customer, spread over the invoices it settles.

A customer pays a round number against a pile of bills, not one invoice at a time.
Booking that as three separate payments by hand is how a shop ends up with an
invoice marked paid that the money never reached, so the split is done in one place
and written in one transaction: either every invoice moves or none of them does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cogwright.domain.base import Service
from cogwright.domain.invoicing import InvoicingService
from cogwright.domain.postings import payment_reference, posting_stamp
from cogwright.specs.clock import Clock
from cogwright.specs.errors import MoneyError, RuleViolationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import Invoice
from cogwright.store.audit import AuditTrail
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository

#: The entity name a receipt is filed under in the audit trail.
RECEIPT_ENTITY = "customer"

#: The prefix a receipt identifier carries.
RECEIPT_PREFIX = "rcpt"


@dataclass(frozen=True)
class Allocation:
    """How much of a receipt went to one invoice, and what is left on it."""

    invoice_number: str
    amount: Money
    outstanding_after: Money

    def to_json(self) -> dict[str, Any]:
        return {
            "invoice_number": self.invoice_number,
            "amount": self.amount.to_json(),
            "outstanding_after": self.outstanding_after.to_json(),
        }


@dataclass(frozen=True)
class Receipt:
    """One payment, and the invoices it settled in the order they were paid."""

    id: str
    customer_code: str
    amount: Money
    allocations: tuple[Allocation, ...]
    received_at: str

    @property
    def allocated(self) -> Money:
        """The part of the receipt that landed on an invoice."""
        total = sum(allocation.amount.minor for allocation in self.allocations)
        return Money(total, self.amount.currency)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "customer_code": self.customer_code,
            "amount": self.amount.to_json(),
            "allocated": self.allocated.to_json(),
            "allocations": [allocation.to_json() for allocation in self.allocations],
            "received_at": self.received_at,
        }


@dataclass(frozen=True)
class ReceiptPreview:
    """What a receipt would do, worked out without touching the book."""

    customer_code: str
    amount: Money
    owed_before: Money
    allocations: tuple[Allocation, ...]

    @property
    def owed_after(self) -> Money:
        """What the account would still owe once the receipt landed."""
        paid = sum(allocation.amount.minor for allocation in self.allocations)
        return Money(self.owed_before.minor - paid, self.owed_before.currency)

    def to_json(self) -> dict[str, Any]:
        return {
            "customer_code": self.customer_code,
            "amount": self.amount.to_json(),
            "owed_before": self.owed_before.to_json(),
            "owed_after": self.owed_after.to_json(),
            "allocations": [allocation.to_json() for allocation in self.allocations],
        }


class ReceiptService(Service):
    """Takes one payment and spreads it over what the account owes."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._customers = CustomerRepository(database)
        self._invoices = InvoiceRepository(database)
        self._billing = InvoicingService(database, clock, audit)

    def receipt(
        self,
        customer_id: str,
        *,
        actor: str,
        amount: Money,
        on: str | None = None,
        reference: str | None = None,
    ) -> Receipt:
        """Apply one payment to the account's open invoices, oldest first."""
        actor = self.require_actor(actor)
        if amount.minor <= 0:
            raise MoneyError("a receipt must be a positive amount")
        with self.database.transaction():
            stamp = posting_stamp(self.database, self.clock, on)
            payment_reference(self.database, reference, stamp, actor)
            customer = self._customers.get(customer_id)
            open_invoices = self._open_invoices(customer.id, customer.code)
            self._owed(open_invoices, customer.code, amount)
            allocations = self._spread(open_invoices, amount, actor, on)
            receipt = Receipt(
                id=new_id(RECEIPT_PREFIX),
                customer_code=customer.code,
                amount=amount,
                allocations=tuple(allocations),
                received_at=stamp,
            )
            self.record(
                actor=actor,
                action="customer.receipt",
                entity=RECEIPT_ENTITY,
                entity_id=customer.id,
                payload={
                    "receipt": receipt.id,
                    **({"received_at": stamp} if on else {}),
                    **({"reference": reference} if reference else {}),
                    "amount": amount.render(),
                    "invoices": [allocation.invoice_number for allocation in allocations],
                },
            )
        return receipt

    def preview(
        self,
        customer_id: str,
        *,
        amount: Money,
        on: str | None = None,
        reference: str | None = None,
    ) -> ReceiptPreview:
        """Work out which invoices a receipt would settle, and write nothing."""
        if amount.minor <= 0:
            raise MoneyError("a receipt must be a positive amount")
        customer = self._customers.get(customer_id)
        open_invoices = self._open_invoices(customer.id, customer.code)
        owed = self._owed(open_invoices, customer.code, amount)
        stamp = posting_stamp(self.database, self.clock, on)
        payment_reference(self.database, reference, stamp)
        allocations = tuple(self._plan(open_invoices, amount))
        for item in allocations:
            self._billing.preview_payment(item.invoice_number, amount=item.amount, on=on)
        return ReceiptPreview(
            customer_code=customer.code,
            amount=amount,
            owed_before=owed,
            allocations=allocations,
        )

    def _open_invoices(self, customer_id: str, code: str) -> list[Invoice]:
        """The invoices a receipt would walk, oldest first."""
        open_invoices = self._invoices.open_for_customer(customer_id)
        if not open_invoices:
            raise RuleViolationError("nothing is owed by that account", customer=code)
        return open_invoices

    def _owed(self, open_invoices: list[Invoice], code: str, amount: Money) -> Money:
        """What the account owes, refusing a receipt that is larger."""
        owed = Money(
            sum(invoice.outstanding.minor for invoice in open_invoices),
            open_invoices[0].currency,
        )
        if amount.minor > owed.minor:
            raise RuleViolationError(
                "the receipt is larger than the account owes",
                customer=code,
                owed=owed.render(),
                received=amount.render(),
            )
        return owed

    def _plan(self, open_invoices: list[Invoice], amount: Money) -> list[Allocation]:
        """The split itself, with no writes: what each invoice would take.

        The preview and the real receipt both come through here, so a preview cannot
        promise a split the write would not make.
        """
        remaining = amount
        planned: list[Allocation] = []
        for invoice in open_invoices:
            if remaining.minor == 0:
                break
            take = min(remaining.minor, invoice.outstanding.minor)
            planned.append(
                Allocation(
                    invoice_number=invoice.number,
                    amount=Money(take, amount.currency),
                    outstanding_after=Money(invoice.outstanding.minor - take, amount.currency),
                )
            )
            remaining = Money(remaining.minor - take, amount.currency)
        return planned

    def _spread(
        self, open_invoices: list[Invoice], amount: Money, actor: str, on: str | None
    ) -> list[Allocation]:
        """Walk the open invoices in order, taking what each one still needs."""
        remaining = amount
        allocations: list[Allocation] = []
        for invoice in open_invoices:
            if remaining.minor == 0:
                break
            take = min(remaining.minor, invoice.outstanding.minor)
            paid = self._billing.pay(
                invoice.number, actor=actor, amount=Money(take, amount.currency), on=on
            )
            allocations.append(
                Allocation(
                    invoice_number=invoice.number,
                    amount=Money(take, amount.currency),
                    outstanding_after=paid.outstanding,
                )
            )
            remaining = Money(remaining.minor - take, amount.currency)
        return allocations
