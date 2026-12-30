"""The purchasing records refuse what a document cannot say."""

from __future__ import annotations

import pytest

from cogwright.specs.enums import PurchaseOrderState
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.purchasing import (
    PURCHASE_LINE_PREFIX,
    PURCHASE_ORDER_PREFIX,
    SUPPLIER_PREFIX,
    PurchaseOrder,
    PurchaseOrderLine,
)


def _line(**overrides: object) -> PurchaseOrderLine:
    fields: dict[str, object] = {
        "id": new_id(PURCHASE_LINE_PREFIX),
        "purchase_order_id": new_id(PURCHASE_ORDER_PREFIX),
        "part_id": new_id("part"),
        "quantity": 2,
        "unit_cost": Money(1250),
    }
    fields.update(overrides)
    return PurchaseOrderLine(**fields)  # type: ignore[arg-type]


def test_an_order_line_needs_at_least_one_item() -> None:
    with pytest.raises(ValidationError, match="at least one item"):
        _line(quantity=0)


def test_an_order_line_cannot_carry_a_negative_cost() -> None:
    with pytest.raises(MoneyError, match="negative cost"):
        _line(unit_cost=Money(-1))


def test_an_order_number_is_checked() -> None:
    with pytest.raises(ValidationError, match="looks like PO"):
        PurchaseOrder(
            id=new_id(PURCHASE_ORDER_PREFIX),
            number="PO-26-1",
            supplier_id=new_id(SUPPLIER_PREFIX),
            state=PurchaseOrderState.ORDERED,
            currency="USD",
            ordered_at="2026-03-04T05:06:07.890Z",
        )


def test_an_order_is_placed_in_one_currency() -> None:
    with pytest.raises(MoneyError, match="one currency"):
        PurchaseOrder(
            id=new_id(PURCHASE_ORDER_PREFIX),
            number="PO-2026-00001",
            supplier_id=new_id(SUPPLIER_PREFIX),
            state=PurchaseOrderState.ORDERED,
            currency="USD",
            ordered_at="2026-03-04T05:06:07.890Z",
            lines=(_line(unit_cost=Money(1250, "EUR")),),
        )
