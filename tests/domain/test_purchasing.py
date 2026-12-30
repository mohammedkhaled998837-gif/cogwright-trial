"""Purchasing: suppliers, orders, and the receipt that fills the shelf."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.purchasing import PurchasingService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import PurchaseOrderState
from cogwright.specs.errors import ConflictError, RuleViolationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def purchasing(shop: Workshop) -> PurchasingService:
    return PurchasingService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))


def _supplier(purchasing: PurchasingService) -> str:
    supplier = purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    return supplier.code


def test_a_supplier_is_registered_once(
    purchasing: PurchasingService, capsys: pytest.CaptureFixture[str]
) -> None:
    supplier = purchasing.register_supplier(actor="store", code="skf", name="SKF Egypt")
    assert supplier.code == "SKF"
    assert purchasing.suppliers() == [supplier]
    with pytest.raises(ConflictError, match="already uses that code"):
        purchasing.register_supplier(actor="store", code="SKF", name="Another SKF")


def test_an_order_carries_the_catalogue_cost(shop: Workshop, purchasing: PurchasingService) -> None:
    code = _supplier(purchasing)
    order = purchasing.order(actor="store", supplier_code=code, lines=[("BRG-6205", 4)])
    assert order.number == "PO-2026-00001"
    assert order.state is PurchaseOrderState.ORDERED
    assert order.lines[0].unit_cost == shop.part.unit_cost
    assert order.total == Money(shop.part.unit_cost.minor * 4, "USD")


def test_receiving_an_order_puts_the_parts_on_the_shelf(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    code = _supplier(purchasing)
    order = purchasing.order(actor="store", supplier_code=code, lines=[("BRG-6205", 4)])
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 10
    received = purchasing.receive(order.number, actor="store")
    assert received.state is PurchaseOrderState.RECEIVED
    assert received.received_at is not None
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 14


def test_the_same_delivery_cannot_be_received_twice(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    code = _supplier(purchasing)
    order = purchasing.order(actor="store", supplier_code=code, lines=[("BRG-6205", 4)])
    purchasing.receive(order.number, actor="store")
    with pytest.raises(RuleViolationError, match="only an ordered delivery"):
        purchasing.receive(order.number, actor="store")
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 14


def test_a_cancelled_order_moves_no_stock(shop: Workshop, purchasing: PurchasingService) -> None:
    code = _supplier(purchasing)
    order = purchasing.order(actor="store", supplier_code=code, lines=[("BRG-6205", 4)])
    cancelled = purchasing.cancel(order.number, actor="store")
    assert cancelled.state is PurchaseOrderState.CANCELLED
    with pytest.raises(RuleViolationError, match="only an ordered delivery"):
        purchasing.receive(order.number, actor="store")
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 10


def test_an_order_needs_a_line(purchasing: PurchasingService) -> None:
    _supplier(purchasing)
    with pytest.raises(RuleViolationError, match="at least one line"):
        purchasing.order(actor="store", supplier_code="SKF", lines=[])


def test_a_part_cannot_appear_twice_on_one_order(purchasing: PurchasingService) -> None:
    _supplier(purchasing)
    with pytest.raises(ConflictError, match="appears twice"):
        purchasing.order(
            actor="store", supplier_code="SKF", lines=[("BRG-6205", 1), ("BRG-6205", 2)]
        )


def test_an_unknown_supplier_is_refused(purchasing: PurchasingService) -> None:
    from cogwright.specs.errors import NotFoundError

    with pytest.raises(NotFoundError, match="no supplier"):
        purchasing.order(actor="store", supplier_code="NOBODY", lines=[("BRG-6205", 1)])


def test_an_order_is_audited(shop: Workshop, purchasing: PurchasingService) -> None:
    code = _supplier(purchasing)
    order = purchasing.order(actor="store", supplier_code=code, lines=[("BRG-6205", 2)])
    entries = AuditTrail(shop.database, shop.clock).history(
        entity="purchase_order", entity_id=order.id
    )
    assert next(entry.action for entry in entries) == "purchase_order.place"
    assert entries[0].payload["total"] == "25.00"


def test_receiving_at_a_new_cost_teaches_the_catalogue(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    """A price rise that never reaches the catalogue is a margin that disappears."""
    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    order = purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 2)])
    shop.catalogue.update_part(
        shop.part.id, actor="store", unit_cost=Money(1500), unit_price=shop.part.unit_price
    )
    purchasing.receive(order.number, actor="store")
    assert shop.catalogue.part_by_sku("BRG-6205").unit_cost == Money(1250)
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 12


def test_the_cost_change_is_audited_against_the_part(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    order = purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 2)])
    shop.catalogue.update_part(
        shop.part.id, actor="store", unit_cost=Money(1500), unit_price=shop.part.unit_price
    )
    purchasing.receive(order.number, actor="store")
    entries = AuditTrail(shop.database, shop.clock).history(entity="part", entity_id=shop.part.id)
    cost = next(entry for entry in entries if entry.action == "part.cost")
    assert cost.payload["from"] == "15.00"
    assert cost.payload["to"] == "12.50"
    assert cost.payload["sku"] == "BRG-6205"


def test_receiving_at_the_same_cost_changes_nothing(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    order = purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 2)])
    purchasing.receive(order.number, actor="store")
    entries = AuditTrail(shop.database, shop.clock).history(entity="part", entity_id=shop.part.id)
    assert all(entry.action != "part.cost" for entry in entries)
