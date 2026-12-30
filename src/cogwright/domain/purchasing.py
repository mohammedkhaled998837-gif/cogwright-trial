"""Purchasing: who the shop buys from, what it ordered, and what arrived.

Receiving is the only thing that moves stock on the buying side, and it moves it once:
a second receipt of the same order is refused, because a shelf that counts the same
delivery twice is worse than a shelf that misses it.
"""

from __future__ import annotations

from dataclasses import replace

from cogwright.domain.base import Service
from cogwright.specs.clock import Clock
from cogwright.specs.enums import PurchaseOrderState
from cogwright.specs.errors import ConflictError, MoneyError, RuleViolationError
from cogwright.specs.ids import new_id
from cogwright.specs.records.purchasing import (
    PURCHASE_LINE_PREFIX,
    PURCHASE_ORDER_PREFIX,
    SUPPLIER_PREFIX,
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from cogwright.store.audit import AuditTrail
from cogwright.store.catalogue import PartRepository
from cogwright.store.database import Database
from cogwright.store.purchasing import PurchaseOrderRepository, SupplierRepository
from cogwright.store.workorders import SequenceRepository

ENTITY = "purchase_order"
SUPPLIER_ENTITY = "supplier"


class PurchasingService(Service):
    """Suppliers, orders and the receipt that puts parts on the shelf."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._suppliers = SupplierRepository(database)
        self._orders = PurchaseOrderRepository(database)
        self._parts = PartRepository(database)
        self._sequences = SequenceRepository(database)

    # -- suppliers ---------------------------------------------------------
    def register_supplier(
        self, *, actor: str, code: str, name: str, currency: str = "USD", notes: str = ""
    ) -> Supplier:
        actor = self.require_actor(actor)
        with self.database.transaction():
            cleaned = code.strip().upper()
            existing = self.database.query_one(
                "SELECT id FROM suppliers WHERE code = ?", (cleaned,)
            )
            if existing is not None:
                raise ConflictError("a supplier already uses that code", code=cleaned)
            stamp = self.stamp()
            supplier = Supplier(
                id=new_id(SUPPLIER_PREFIX),
                code=cleaned,
                name=name,
                currency=currency,
                notes=notes,
                created_at=stamp,
                updated_at=stamp,
            )
            self._suppliers.add(supplier)
            self.record(
                actor=actor,
                action="supplier.create",
                entity=SUPPLIER_ENTITY,
                entity_id=supplier.id,
                payload={"code": supplier.code, "name": supplier.name},
            )
        return supplier

    def suppliers(self, *, limit: int = 100) -> list[Supplier]:
        return self._suppliers.list(limit=limit)

    # -- orders ------------------------------------------------------------
    def order(
        self,
        *,
        actor: str,
        supplier_code: str,
        lines: list[tuple[str, int]],
        note: str = "",
    ) -> PurchaseOrder:
        """Place an order for a list of (sku, quantity) pairs, at today's cost."""
        actor = self.require_actor(actor)
        if not lines:
            raise RuleViolationError("an order needs at least one line")
        with self.database.transaction():
            supplier = self._suppliers.by_code(supplier_code)
            if not supplier.is_active:
                raise RuleViolationError("that supplier is not active", code=supplier.code)
            built: list[PurchaseOrderLine] = []
            seen: set[str] = set()
            for sku, quantity in lines:
                part = self._parts.by_sku(sku)
                if part.id in seen:
                    raise ConflictError("a part appears twice on one order", sku=part.sku)
                seen.add(part.id)
                if part.currency != supplier.currency:
                    raise MoneyError(
                        "the part is costed in another currency than the supplier quotes",
                        part=part.currency,
                        supplier=supplier.currency,
                    )
                built.append(
                    PurchaseOrderLine(
                        id=new_id(PURCHASE_LINE_PREFIX),
                        purchase_order_id=new_id(PURCHASE_ORDER_PREFIX),
                        part_id=part.id,
                        quantity=quantity,
                        unit_cost=part.unit_cost,
                    )
                )
            stamp = self.stamp()
            order_id = new_id(PURCHASE_ORDER_PREFIX)
            number = f"PO-{self.clock.now().year:04d}-{self._sequences.next('purchase_order'):05d}"
            order = PurchaseOrder(
                id=order_id,
                number=number,
                supplier_id=supplier.id,
                state=PurchaseOrderState.ORDERED,
                currency=supplier.currency,
                ordered_at=stamp,
                lines=tuple(replace(line, purchase_order_id=order_id) for line in built),
                note=note,
                created_at=stamp,
                updated_at=stamp,
            )
            self._orders.add(order)
            self.record(
                actor=actor,
                action="purchase_order.place",
                entity=ENTITY,
                entity_id=order.id,
                payload={
                    "number": order.number,
                    "supplier": supplier.code,
                    "total": order.total.render(),
                },
            )
        return order

    def receive(self, number: str, *, actor: str) -> PurchaseOrder:
        """Take delivery: every line goes onto the shelf, once."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.by_number(number)
            if order.state is not PurchaseOrderState.ORDERED:
                raise RuleViolationError(
                    "only an ordered delivery can be received",
                    number=order.number,
                    state=order.state.value,
                )
            stamp = self.stamp()
            for line in order.lines:
                self._parts.adjust_stock(line.part_id, line.quantity, updated_at=stamp)
                self._refresh_cost(line, actor=actor, stamp=stamp)
            updated = self._orders.save(
                replace(
                    order,
                    state=PurchaseOrderState.RECEIVED,
                    received_at=stamp,
                    updated_at=stamp,
                )
            )
            self.record(
                actor=actor,
                action="purchase_order.receive",
                entity=ENTITY,
                entity_id=order.id,
                payload={
                    "number": order.number,
                    "lines": len(order.lines),
                    "total": order.total.render(),
                },
            )
        return updated

    def _refresh_cost(self, line: PurchaseOrderLine, *, actor: str, stamp: str) -> None:
        """Take the cost the supplier actually charged into the catalogue.

        A price rise that never reaches the catalogue is a margin that quietly
        disappears: the next job is quoted at the old cost and the shop finds out at the
        end of the quarter. The line keeps what was ordered; the part learns what it now
        costs.
        """
        part = self._parts.get(line.part_id)
        if part.unit_cost == line.unit_cost:
            return
        self._parts.save(
            replace(
                part,
                unit_cost=line.unit_cost,
                unit_price=part.unit_price,
                updated_at=stamp,
            )
        )
        self.record(
            actor=actor,
            action="part.cost",
            entity="part",
            entity_id=part.id,
            payload={
                "sku": part.sku,
                "from": part.unit_cost.render(),
                "to": line.unit_cost.render(),
                "order": line.purchase_order_id,
            },
        )

    def cancel(self, number: str, *, actor: str) -> PurchaseOrder:
        """Cancel an order that has not arrived."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.by_number(number)
            if order.state is not PurchaseOrderState.ORDERED:
                raise RuleViolationError(
                    "only an ordered delivery can be cancelled",
                    number=order.number,
                    state=order.state.value,
                )
            updated = self._orders.save(
                replace(
                    order,
                    state=PurchaseOrderState.CANCELLED,
                    updated_at=self.stamp(),
                )
            )
            self.record(
                actor=actor,
                action="purchase_order.cancel",
                entity=ENTITY,
                entity_id=order.id,
                payload={"number": order.number},
            )
        return updated

    def orders(
        self, *, state: PurchaseOrderState | None = None, limit: int = 100
    ) -> list[PurchaseOrder]:
        return self._orders.list(state=state, limit=limit)

    def order_by_number(self, number: str) -> PurchaseOrder:
        return self._orders.by_number(number)
