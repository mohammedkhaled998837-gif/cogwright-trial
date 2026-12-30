"""Supplier and purchase-order persistence."""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import PurchaseOrderState
from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.purchasing import (
    PURCHASE_LINE_PREFIX,
    PURCHASE_ORDER_PREFIX,
    SUPPLIER_PREFIX,
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error


def supplier_from_row(row: sqlite3.Row) -> Supplier:
    return Supplier(
        id=str(row["id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        currency=str(row["currency"]),
        notes=str(row["notes"]),
        is_active=bool(row["is_active"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class SupplierRepository:
    """Reads and writes the `suppliers` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, supplier: Supplier) -> Supplier:
        try:
            self._database.execute(
                "INSERT INTO suppliers (id, code, name, currency, notes, is_active, created_at, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    supplier.id,
                    supplier.code,
                    supplier.name,
                    supplier.currency,
                    supplier.notes,
                    int(supplier.is_active),
                    supplier.created_at,
                    supplier.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="supplier", detail=f"code {supplier.code}"
            ) from failure
        return supplier

    def get(self, supplier_id: str) -> Supplier:
        parse_id(supplier_id, SUPPLIER_PREFIX)
        row = self._database.query_one(
            "SELECT id, code, name, currency, notes, is_active, created_at, updated_at "
            "FROM suppliers WHERE id = ?",
            (supplier_id,),
        )
        if row is None:
            raise NotFoundError("no such supplier", supplier_id=supplier_id)
        return supplier_from_row(row)

    def by_code(self, code: str) -> Supplier:
        row = self._database.query_one(
            "SELECT id, code, name, currency, notes, is_active, created_at, updated_at "
            "FROM suppliers WHERE code = ?",
            (code.strip().upper(),),
        )
        if row is None:
            raise NotFoundError("no supplier with that code", code=code)
        return supplier_from_row(row)

    def list(self, *, limit: int = 100) -> list[Supplier]:
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, code, name, currency, notes, is_active, created_at, updated_at "
            "FROM suppliers ORDER BY code LIMIT ?",
            (limit,),
        )
        return [supplier_from_row(row) for row in rows]


class PurchaseOrderRepository:
    """Reads and writes orders and their lines."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, order: PurchaseOrder) -> PurchaseOrder:
        try:
            self._database.execute(
                "INSERT INTO purchase_orders (id, number, supplier_id, state, currency, "
                "ordered_at, received_at, note, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    order.id,
                    order.number,
                    order.supplier_id,
                    order.state.value,
                    order.currency,
                    order.ordered_at,
                    order.received_at,
                    order.note,
                    order.created_at,
                    order.updated_at,
                ),
            )
            for line in order.lines:
                self._database.execute(
                    "INSERT INTO purchase_order_lines (id, purchase_order_id, part_id, quantity, "
                    "unit_cost_minor) VALUES (?, ?, ?, ?, ?)",
                    (
                        line.id,
                        order.id,
                        line.part_id,
                        line.quantity,
                        line.unit_cost.minor,
                    ),
                )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="purchase order", detail=f"number {order.number}"
            ) from failure
        return order

    def save(self, order: PurchaseOrder) -> PurchaseOrder:
        self._database.execute(
            "UPDATE purchase_orders SET state = ?, received_at = ?, updated_at = ? WHERE id = ?",
            (order.state.value, order.received_at, order.updated_at, order.id),
        )
        return self.get(order.id)

    def get(self, order_id: str) -> PurchaseOrder:
        parse_id(order_id, PURCHASE_ORDER_PREFIX)
        row = self._database.query_one(
            "SELECT id, number, supplier_id, state, currency, ordered_at, received_at, note, "
            "created_at, updated_at FROM purchase_orders WHERE id = ?",
            (order_id,),
        )
        if row is None:
            raise NotFoundError("no such purchase order", order_id=order_id)
        return self._order_from_row(row)

    def by_number(self, number: str) -> PurchaseOrder:
        row = self._database.query_one(
            "SELECT id, number, supplier_id, state, currency, ordered_at, received_at, note, "
            "created_at, updated_at FROM purchase_orders WHERE number = ?",
            (number.strip(),),
        )
        if row is None:
            raise NotFoundError("no such purchase order", number=number)
        return self._order_from_row(row)

    def list(
        self, *, state: PurchaseOrderState | None = None, limit: int = 100
    ) -> list[PurchaseOrder]:
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, number, supplier_id, state, currency, ordered_at, received_at, note, "
            "created_at, updated_at FROM purchase_orders "
            "WHERE (? IS NULL OR state = ?) ORDER BY ordered_at DESC, number DESC LIMIT ?",
            (None if state is None else state.value, None if state is None else state.value, limit),
        )
        return [self._order_from_row(row) for row in rows]

    def _order_from_row(self, row: sqlite3.Row) -> PurchaseOrder:
        order_id = str(row["id"])
        currency = str(row["currency"])
        lines = tuple(
            PurchaseOrderLine(
                id=str(line["id"]),
                purchase_order_id=order_id,
                part_id=str(line["part_id"]),
                quantity=int(line["quantity"]),
                unit_cost=Money(int(line["unit_cost_minor"]), currency),
            )
            for line in self._database.query(
                "SELECT id, part_id, quantity, unit_cost_minor FROM purchase_order_lines "
                "WHERE purchase_order_id = ? ORDER BY id",
                (order_id,),
            )
        )
        return PurchaseOrder(
            id=order_id,
            number=str(row["number"]),
            supplier_id=str(row["supplier_id"]),
            state=PurchaseOrderState(str(row["state"])),
            currency=currency,
            ordered_at=str(row["ordered_at"]),
            lines=lines,
            received_at=None if row["received_at"] is None else str(row["received_at"]),
            note=str(row["note"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )


__all__ = [
    "PURCHASE_LINE_PREFIX",
    "PurchaseOrderRepository",
    "SupplierRepository",
    "supplier_from_row",
]
