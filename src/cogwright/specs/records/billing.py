"""Labour, parts, quotations and invoices: the money side of a job.

The records re-check the arithmetic the database also enforces. That is not
duplication for its own sake: the database protects the file, and the record
protects anything that builds a quotation in memory before writing it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import RateClass
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import PART_PREFIX
from cogwright.specs.records.text import require_text
from cogwright.specs.records.work import WORK_ORDER_PREFIX

LABOUR_PREFIX = "lab"
PART_LINE_PREFIX = "pln"
QUOTATION_PREFIX = "quo"
INVOICE_PREFIX = "inv"
PAYMENT_PREFIX = "pay"
CREDIT_NOTE_PREFIX = "crn"
REFUND_PREFIX = "rfd"
WRITE_OFF_PREFIX = "wro"
RECOVERY_PREFIX = "rcv"

_INVOICE_NUMBER = re.compile(r"^INV-\d{4}-\d{5}$")


def _same_currency(*amounts: Money) -> str:
    currency = amounts[0].currency
    for amount in amounts[1:]:
        if amount.currency != currency:
            raise MoneyError(
                "all amounts on one document share a currency",
                expected=currency,
                found=amount.currency,
            )
    return currency


@dataclass(frozen=True)
class LabourLine:
    """Hours booked by one technician at one rate class."""

    id: str
    work_order_id: str
    technician: str
    rate_class: RateClass
    hours: Hours
    rate: Money
    performed_on: str
    note: str = ""
    recorded_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, LABOUR_PREFIX)
        parse_id(self.work_order_id, WORK_ORDER_PREFIX)
        object.__setattr__(
            self, "technician", require_text(self.technician, "technician", maximum=80)
        )
        object.__setattr__(
            self, "note", require_text(self.note, "note", maximum=500, allow_empty=True)
        )
        if self.hours.hundredths <= 0:
            raise ValidationError("booked labour must be a positive duration")
        if self.rate.is_negative:
            raise MoneyError("a labour rate must not be negative")

    @property
    def amount(self) -> Money:
        """Hours at the rate, rounded half up at the minor unit."""
        return self.rate.scaled(self.hours.as_decimal())

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "work_order_id": self.work_order_id,
            "technician": self.technician,
            "rate_class": self.rate_class.value,
            "hours": self.hours.to_json(),
            "rate": self.rate.to_json(),
            "amount": self.amount.to_json(),
            "performed_on": self.performed_on,
            "note": self.note,
            "recorded_at": self.recorded_at,
        }


@dataclass(frozen=True)
class PartLine:
    """A quantity of one catalogue item fitted to a job."""

    id: str
    work_order_id: str
    part_id: str
    quantity: int
    unit_price: Money
    unit_cost: Money
    note: str = ""
    recorded_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, PART_LINE_PREFIX)
        parse_id(self.work_order_id, WORK_ORDER_PREFIX)
        parse_id(self.part_id, PART_PREFIX)
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int):
            raise ValidationError("quantity must be an integer")
        if self.quantity < 1:
            raise ValidationError("quantity must be at least one")
        _same_currency(self.unit_price, self.unit_cost)
        if self.unit_price.is_negative or self.unit_cost.is_negative:
            raise MoneyError("part amounts must not be negative")
        object.__setattr__(
            self, "note", require_text(self.note, "note", maximum=500, allow_empty=True)
        )

    @property
    def amount(self) -> Money:
        return Money(self.unit_price.minor * self.quantity, self.unit_price.currency)

    @property
    def cost(self) -> Money:
        return Money(self.unit_cost.minor * self.quantity, self.unit_cost.currency)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "work_order_id": self.work_order_id,
            "part_id": self.part_id,
            "quantity": self.quantity,
            "unit_price": self.unit_price.to_json(),
            "unit_cost": self.unit_cost.to_json(),
            "amount": self.amount.to_json(),
            "note": self.note,
            "recorded_at": self.recorded_at,
        }


__all__ = [
    "LabourLine",
    "PartLine",
]
