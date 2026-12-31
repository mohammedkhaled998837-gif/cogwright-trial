"""The documents a shop sends: quotations, invoices and payment previews.

Kept apart from the lines they are built from, because a line is arithmetic and a document is a
state machine: a quotation is sent and accepted, an invoice is issued, paid, credited or written
off, and the transitions are what the shop is actually recording.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import InvoiceState, QuotationState
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing import _same_currency
from cogwright.specs.records.text import require_text
from cogwright.specs.records.work import WORK_ORDER_PREFIX

QUOTATION_PREFIX = "quo"
INVOICE_PREFIX = "inv"
PAYMENT_PREFIX = "pay"
CREDIT_NOTE_PREFIX = "crn"
REFUND_PREFIX = "rfd"
WRITE_OFF_PREFIX = "wro"
RECOVERY_PREFIX = "rcv"

_INVOICE_NUMBER = re.compile(r"^INV-\d{4}-\d{5}$")


@dataclass(frozen=True)
class Quotation:
    """A priced revision of the work, offered to the customer."""

    id: str
    work_order_id: str
    revision: int
    state: QuotationState
    labour: Money
    parts: Money
    subtotal: Money
    discount: Money
    tax: Money
    total: Money
    covered: Money
    tax_rate_basis_points: int
    note: str = ""
    issued_at: str | None = None
    expires_at: str | None = None
    accepted_at: str | None = None
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, QUOTATION_PREFIX)
        parse_id(self.work_order_id, WORK_ORDER_PREFIX)
        if self.revision < 1:
            raise ValidationError("a quotation revision starts at one", revision=self.revision)
        currency = _same_currency(
            self.labour,
            self.parts,
            self.subtotal,
            self.discount,
            self.tax,
            self.total,
            self.covered,
        )
        if self.subtotal != self.labour + self.parts:
            raise MoneyError(
                "subtotal must equal labour plus parts",
                currency=currency,
                subtotal=self.subtotal.render(),
            )
        if self.discount.minor > self.subtotal.minor:
            raise MoneyError(
                "a discount cannot exceed the subtotal", discount=self.discount.render()
            )
        expected = self.subtotal - self.discount - self.covered + self.tax
        if self.total != expected:
            raise MoneyError(
                "total must equal subtotal minus discount minus covered plus tax",
                total=self.total.render(),
                expected=expected.render(),
            )
        if self.tax_rate_basis_points < 0:
            raise ValidationError("a tax rate cannot be negative")
        object.__setattr__(
            self, "note", require_text(self.note, "note", maximum=1000, allow_empty=True)
        )

    @property
    def currency(self) -> str:
        return self.total.currency

    @property
    def chargeable(self) -> Money:
        """What the customer actually owes, before tax."""
        return self.subtotal - self.discount - self.covered

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "work_order_id": self.work_order_id,
            "revision": self.revision,
            "state": self.state.value,
            "currency": self.currency,
            "labour": self.labour.to_json(),
            "parts": self.parts.to_json(),
            "subtotal": self.subtotal.to_json(),
            "discount": self.discount.to_json(),
            "tax": self.tax.to_json(),
            "total": self.total.to_json(),
            "covered": self.covered.to_json(),
            "tax_rate_basis_points": self.tax_rate_basis_points,
            "note": self.note,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "accepted_at": self.accepted_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class Invoice:
    """What the customer is billed, and what they have paid of it."""

    id: str
    number: str
    work_order_id: str
    quotation_id: str
    state: InvoiceState
    subtotal: Money
    tax: Money
    total: Money
    paid: Money
    credited: Money | None = None
    written_off: Money | None = None
    issued_at: str | None = None
    due_at: str | None = None
    note: str = ""
    created_at: str = ""
    updated_at: str = ""
    supplement_to: str | None = None

    def __post_init__(self) -> None:
        parse_id(self.id, INVOICE_PREFIX)
        parse_id(self.work_order_id, WORK_ORDER_PREFIX)
        parse_id(self.quotation_id, QUOTATION_PREFIX)
        if not _INVOICE_NUMBER.fullmatch(self.number):
            raise ValidationError("invoice numbers look like INV-2026-00042", number=self.number)
        if self.credited is None:
            object.__setattr__(self, "credited", Money.zero(self.total.currency))
        if self.written_off is None:
            object.__setattr__(self, "written_off", Money.zero(self.total.currency))
        _same_currency(self.subtotal, self.tax, self.total, self.paid, self._credited)
        if self.total != self.subtotal + self.tax:
            raise MoneyError(
                "invoice total must equal subtotal plus tax", total=self.total.render()
            )
        if self.paid.minor > self.total.minor:
            raise MoneyError(
                "a payment cannot exceed the invoice total",
                paid=self.paid.render(),
                total=self.total.render(),
            )
        if self.paid.minor + self._credited.minor + self._written_off.minor > self.total.minor:
            raise MoneyError(
                "payments, credits and write-offs cannot exceed the invoice total",
                paid=self.paid.render(),
                credited=self._credited.render(),
                written_off=self._written_off.render(),
                total=self.total.render(),
            )
        object.__setattr__(
            self, "note", require_text(self.note, "note", maximum=1000, allow_empty=True)
        )

    @property
    def credited_amount(self) -> Money:
        """The credited amount, zero when the invoice carries no credit note.

        The field is optional so an invoice can be built without one; this is the reading
        every caller should use, and it never returns `None`.
        """
        return Money.zero(self.total.currency) if self.credited is None else self.credited

    @property
    def _credited(self) -> Money:
        """The credited amount, for the code that already reads it under this name."""
        return self.credited_amount

    @property
    def written_off_amount(self) -> Money:
        """The written-off amount, zero when nothing has been given up on."""
        return Money.zero(self.total.currency) if self.written_off is None else self.written_off

    @property
    def _written_off(self) -> Money:
        """The written-off amount, for the code that already reads it under this name."""
        return self.written_off_amount

    @property
    def currency(self) -> str:
        return self.total.currency

    @property
    def outstanding(self) -> Money:
        """What the customer still owes, after payments, credit notes and write-offs."""
        if self.state is InvoiceState.VOID:
            return Money.zero(self.currency)
        return self.total - self.paid - self._credited - self._written_off

    def settled_by(self, paid: Money, credited: Money) -> bool:
        """Whether a payment and a credit together close this bill.

        The rule was written at each of the four places that decides an invoice's state -
        paying, crediting, refunding - and a rule in four places is four chances to disagree.
        """
        return paid.minor + credited.minor == self.total.minor

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "work_order_id": self.work_order_id,
            "quotation_id": self.quotation_id,
            **({"supplement_to": self.supplement_to} if self.supplement_to else {}),
            "state": self.state.value,
            "currency": self.currency,
            "subtotal": self.subtotal.to_json(),
            "tax": self.tax.to_json(),
            "total": self.total.to_json(),
            "paid": self.paid.to_json(),
            "credited": self._credited.to_json(),
            "written_off": self._written_off.to_json(),
            "outstanding": self.outstanding.to_json(),
            "issued_at": self.issued_at,
            "due_at": self.due_at,
            "note": self.note,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class PaymentPreview:
    """What a payment would leave on an invoice, and how much of it is a recovery."""

    number: str
    currency: str
    outstanding_before: Money
    paying: Money
    recovered: Money
    outstanding_after: Money
