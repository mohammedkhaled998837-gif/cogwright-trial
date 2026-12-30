"""The purchasing store: suppliers and orders read back as they were written."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.purchasing import PurchasingService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import PurchaseOrderState
from cogwright.specs.errors import NotFoundError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.purchasing import PurchaseOrderRepository, SupplierRepository


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def purchasing(shop: Workshop) -> PurchasingService:
    return PurchasingService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))


def test_a_supplier_is_read_back_by_id_and_by_code(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    supplier = purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    repository = SupplierRepository(shop.database)
    assert repository.get(supplier.id) == supplier
    assert repository.by_code("skf") == supplier


def test_an_unknown_supplier_id_is_a_missing_record(shop: Workshop) -> None:
    repository = SupplierRepository(shop.database)
    with pytest.raises(NotFoundError, match="no such supplier"):
        repository.get("sup_01J8Z0K4M2V7Q3R5T9W2X4Y6ZB")


def test_a_supplier_listing_refuses_an_impossible_limit(shop: Workshop) -> None:
    repository = SupplierRepository(shop.database)
    with pytest.raises(ValidationError, match="limit must be between"):
        repository.list(limit=0)


def test_an_order_is_read_back_with_its_lines(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    order = purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 3)])
    repository = PurchaseOrderRepository(shop.database)
    assert repository.get(order.id) == order
    assert repository.by_number(order.number) == order
    assert purchasing.order_by_number(order.number) == order


def test_an_order_listing_can_be_filtered_by_state(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    order = purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 1)])
    purchasing.receive(order.number, actor="store")
    assert purchasing.orders(state=PurchaseOrderState.ORDERED) == []
    assert [row.number for row in purchasing.orders(state=PurchaseOrderState.RECEIVED)] == [
        order.number
    ]


def test_an_unknown_order_is_a_missing_record(shop: Workshop) -> None:
    repository = PurchaseOrderRepository(shop.database)
    with pytest.raises(NotFoundError, match="no such purchase order"):
        repository.by_number("PO-2026-00099")


def test_a_saved_order_keeps_its_state_and_its_date(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    order = purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 2)])
    received = purchasing.receive(order.number, actor="store")
    repository = PurchaseOrderRepository(shop.database)
    assert repository.get(received.id).received_at == received.received_at


def test_an_inactive_supplier_cannot_be_ordered_from(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    from cogwright.specs.errors import RuleViolationError

    supplier = purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt")
    shop.database.execute("UPDATE suppliers SET is_active = 0 WHERE id = ?", (supplier.id,))
    with pytest.raises(RuleViolationError, match="not active"):
        purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 1)])


def test_a_part_costed_in_another_currency_is_refused(
    shop: Workshop, purchasing: PurchasingService
) -> None:
    from cogwright.specs.errors import MoneyError

    purchasing.register_supplier(actor="store", code="SKF", name="SKF Egypt", currency="EUR")
    with pytest.raises(MoneyError, match="another currency"):
        purchasing.order(actor="store", supplier_code="SKF", lines=[("BRG-6205", 1)])
