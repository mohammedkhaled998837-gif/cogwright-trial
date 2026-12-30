"""Suppliers, and the orders a shop places on them.

A purchase order line carries the cost it was ordered at, not the part's current cost:
the supplier invoiced the price on the order, and a cost that moves in the catalogue
afterwards must not rewrite what the shop agreed to pay.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import PurchaseOrderState
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import PART_PREFIX
from cogwright.specs.records.text import require_code, require_text

SUPPLIER_PREFIX = "sup"
PURCHASE_ORDER_PREFIX = "po"
PURCHASE_LINE_PREFIX = "pol"

_ORDER_NUMBER = re.compile(r"^PO-\d{4}-\d{5}$")


@dataclass(frozen=True)
class Supplier:
    """Who the shop buys parts from."""

    id: str
    code: str
    name: str
    currency: str = "USD"
    notes: str = ""
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, SUPPLIER_PREFIX)
        object.__setattr__(self, "code", require_code(self.code, "code"))
        object.__setattr__(self, "name", require_text(self.name, "name", maximum=120))
        object.__setattr__(
            self, "notes", require_text(self.notes, "notes", maximum=2000, allow_empty=True)
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "currency": self.currency,
            "notes": self.notes,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class PurchaseOrderLine:
    """One part on an order, at the cost the supplier quoted."""

    id: str
    purchase_order_id: str
    part_id: str
    quantity: int
    unit_cost: Money

    def __post_init__(self) -> None:
        parse_id(self.id, PURCHASE_LINE_PREFIX)
        parse_id(self.purchase_order_id, PURCHASE_ORDER_PREFIX)
        parse_id(self.part_id, PART_PREFIX)
        if self.quantity < 1:
            raise ValidationError("an order line is at least one item", quantity=self.quantity)
        if self.unit_cost.minor < 0:
            raise MoneyError("an order line cannot carry a negative cost")

    @property
    def amount(self) -> Money:
        return Money(self.unit_cost.minor * self.quantity, self.unit_cost.currency)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "part_id": self.part_id,
            "quantity": self.quantity,
            "unit_cost": self.unit_cost.to_json(),
            "amount": self.amount.to_json(),
        }


@dataclass(frozen=True)
class PurchaseOrder:
    """What the shop asked a supplier for, and whether it arrived."""

    id: str
    number: str
    supplier_id: str
    state: PurchaseOrderState
    currency: str
    ordered_at: str
    lines: tuple[PurchaseOrderLine, ...] = ()
    received_at: str | None = None
    note: str = ""
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, PURCHASE_ORDER_PREFIX)
        parse_id(self.supplier_id, SUPPLIER_PREFIX)
        if _ORDER_NUMBER.match(self.number) is None:
            raise ValidationError("an order number looks like PO-0000-00000", number=self.number)
        for line in self.lines:
            if line.unit_cost.currency != self.currency:
                raise MoneyError(
                    "an order is placed in one currency",
                    order=self.currency,
                    line=line.unit_cost.currency,
                )

    @property
    def total(self) -> Money:
        return Money(sum(line.amount.minor for line in self.lines), self.currency)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "supplier_id": self.supplier_id,
            "state": self.state.value,
            "currency": self.currency,
            "ordered_at": self.ordered_at,
            "received_at": self.received_at,
            "total": self.total.to_json(),
            "note": self.note,
            "lines": [line.to_json() for line in self.lines],
        }
