"""Parts and labour rates: the price list the shop works from."""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import PartClass
from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import PART_PREFIX, Part
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error
from cogwright.store.labour_rates import (
    LabourRateRepository,
    rate_from_row,
)
from cogwright.store.stock_counts import StockCountRepository

_PART_COLUMNS = (
    "id, sku, name, part_class, currency, unit_cost_minor, unit_price_minor, stock_on_hand, "
    "reorder_point, superseded_by, is_active, created_at, updated_at"
)
_RATE_COLUMNS = "rate_class, currency, hourly_rate_minor, updated_at"


def part_from_row(row: sqlite3.Row) -> Part:
    currency = str(row["currency"])
    superseded = row["superseded_by"]
    return Part(
        id=str(row["id"]),
        sku=str(row["sku"]),
        name=str(row["name"]),
        part_class=PartClass(str(row["part_class"])),
        unit_cost=Money(int(row["unit_cost_minor"]), currency),
        unit_price=Money(int(row["unit_price_minor"]), currency),
        stock_on_hand=int(row["stock_on_hand"]),
        reorder_point=int(row["reorder_point"]),
        superseded_by=None if superseded is None else str(superseded),
        is_active=bool(row["is_active"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class PartRepository:
    """Reads and writes the `parts` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, part: Part) -> Part:
        try:
            self._database.execute(
                "INSERT INTO parts (id, sku, name, part_class, currency, unit_cost_minor, "
                "unit_price_minor, stock_on_hand, reorder_point, superseded_by, is_active, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    part.id,
                    part.sku,
                    part.name,
                    part.part_class.value,
                    part.currency,
                    part.unit_cost.minor,
                    part.unit_price.minor,
                    part.stock_on_hand,
                    part.reorder_point,
                    part.superseded_by,
                    int(part.is_active),
                    part.created_at,
                    part.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(failure, entity="part", detail=f"sku {part.sku}") from failure
        return part

    def get(self, part_id: str) -> Part:
        parse_id(part_id, PART_PREFIX)
        row = self._database.query_one(
            "SELECT id, sku, name, part_class, currency, unit_cost_minor, unit_price_minor, "
            "stock_on_hand, reorder_point, superseded_by, is_active, created_at, "
            "updated_at FROM parts WHERE id = ?",
            (part_id,),
        )
        if row is None:
            raise NotFoundError("no such part", part_id=part_id)
        return part_from_row(row)

    def by_sku(self, sku: str) -> Part:
        row = self._database.query_one(
            "SELECT id, sku, name, part_class, currency, unit_cost_minor, unit_price_minor, "
            "stock_on_hand, reorder_point, superseded_by, is_active, created_at, "
            "updated_at FROM parts WHERE sku = ?",
            (sku.strip().upper(),),
        )
        if row is None:
            raise NotFoundError("no such part", sku=sku)
        return part_from_row(row)

    def find_by_sku(self, sku: str) -> Part | None:
        row = self._database.query_one(
            "SELECT id, sku, name, part_class, currency, unit_cost_minor, unit_price_minor, "
            "stock_on_hand, reorder_point, superseded_by, is_active, created_at, "
            "updated_at FROM parts WHERE sku = ?",
            (sku.strip().upper(),),
        )
        return None if row is None else part_from_row(row)

    def list(
        self,
        *,
        part_class: PartClass | None = None,
        active_only: bool = False,
        below_reorder_point: bool = False,
        limit: int = 100,
    ) -> list[Part]:
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        wanted = None if part_class is None else part_class.value
        rows = self._database.query(
            """
            SELECT id, sku, name, part_class, currency, unit_cost_minor,
                   unit_price_minor, stock_on_hand, reorder_point, superseded_by,
                   is_active, created_at, updated_at
              FROM parts
             WHERE (? IS NULL OR part_class = ?)
               AND (? = 0 OR is_active = 1)
               AND (? = 0 OR stock_on_hand <= reorder_point)
             ORDER BY sku LIMIT ?
            """,
            (wanted, wanted, 1 if active_only else 0, 1 if below_reorder_point else 0, limit),
        )
        return [part_from_row(row) for row in rows]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM parts") or 0)

    def save(self, part: Part) -> Part:
        try:
            self._database.execute(
                """
                UPDATE parts
                   SET sku = ?, name = ?, part_class = ?, unit_cost_minor = ?,
                       unit_price_minor = ?, stock_on_hand = ?, reorder_point = ?,
                       superseded_by = ?, is_active = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    part.sku,
                    part.name,
                    part.part_class.value,
                    part.unit_cost.minor,
                    part.unit_price.minor,
                    part.stock_on_hand,
                    part.reorder_point,
                    part.superseded_by,
                    int(part.is_active),
                    part.updated_at,
                    part.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(failure, entity="part", detail=f"id {part.id}") from failure
        return self.get(part.id)

    def adjust_stock(self, part_id: str, delta: int, *, updated_at: str) -> Part:
        """Move stock by `delta`, refusing to go below zero."""
        if isinstance(delta, bool) or not isinstance(delta, int):
            raise ValidationError("a stock movement is a whole number of items")
        part = self.get(part_id)
        resulting = part.stock_on_hand + delta
        if resulting < 0:
            raise ValidationError(
                "stock would go below zero",
                part_id=part_id,
                stock_on_hand=part.stock_on_hand,
                delta=delta,
            )
        return self.save(
            Part(
                id=part.id,
                sku=part.sku,
                name=part.name,
                part_class=part.part_class,
                unit_cost=part.unit_cost,
                unit_price=part.unit_price,
                stock_on_hand=resulting,
                reorder_point=part.reorder_point,
                superseded_by=part.superseded_by,
                is_active=part.is_active,
                created_at=part.created_at,
                updated_at=updated_at,
            )
        )


__all__ = [
    "LabourRateRepository",
    "PartRepository",
    "StockCountRepository",
    "part_from_row",
    "rate_from_row",
]
