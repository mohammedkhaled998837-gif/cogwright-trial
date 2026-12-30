"""Labour lines, part lines, quotations and invoices."""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import RateClass
from cogwright.specs.errors import NotFoundError, StorageError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing import (
    LABOUR_PREFIX,
    PART_LINE_PREFIX,
    LabourLine,
    PartLine,
)
from cogwright.specs.records.work import WORK_ORDER_PREFIX
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error
from cogwright.store.quotations import QuotationRepository

_LABOUR_COLUMNS = (
    "id, work_order_id, technician, rate_class, hours_hundredths, rate_minor, performed_on, "
    "note, recorded_at"
)
_PART_LINE_COLUMNS = (
    "id, work_order_id, part_id, quantity, unit_price_minor, unit_cost_minor, note, recorded_at"
)


def labour_from_row(row: sqlite3.Row) -> LabourLine:
    # Lines carry an amount, not a currency: the currency is the job's, and the
    # reader joins the work order for it so a line can never disagree with its job.
    currency = str(row["currency"])
    return LabourLine(
        id=str(row["id"]),
        work_order_id=str(row["work_order_id"]),
        technician=str(row["technician"]),
        rate_class=RateClass(str(row["rate_class"])),
        hours=Hours(int(row["hours_hundredths"])),
        rate=Money(int(row["rate_minor"]), currency),
        performed_on=str(row["performed_on"]),
        note=str(row["note"]),
        recorded_at=str(row["recorded_at"]),
    )


def part_line_from_row(row: sqlite3.Row) -> PartLine:
    currency = str(row["currency"])
    return PartLine(
        id=str(row["id"]),
        work_order_id=str(row["work_order_id"]),
        part_id=str(row["part_id"]),
        quantity=int(row["quantity"]),
        unit_price=Money(int(row["unit_price_minor"]), currency),
        unit_cost=Money(int(row["unit_cost_minor"]), currency),
        note=str(row["note"]),
        recorded_at=str(row["recorded_at"]),
    )


class LabourLineRepository:
    """Reads and writes the `work_order_labour` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, line: LabourLine) -> LabourLine:
        try:
            self._database.execute(
                "INSERT INTO work_order_labour (id, work_order_id, technician, rate_class, "
                "hours_hundredths, rate_minor, performed_on, note, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    line.id,
                    line.work_order_id,
                    line.technician,
                    line.rate_class.value,
                    line.hours.hundredths,
                    line.rate.minor,
                    line.performed_on,
                    line.note,
                    line.recorded_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="labour line", detail=f"work order {line.work_order_id}"
            ) from failure
        return line

    def list_for(self, work_order_id: str) -> list[LabourLine]:
        parse_id(work_order_id, WORK_ORDER_PREFIX)
        rows = self._database.query(
            "SELECT l.id, l.work_order_id, l.technician, l.rate_class, l.hours_hundredths, "
            "l.rate_minor, l.performed_on, l.note, l.recorded_at, w.currency "
            "FROM work_order_labour l JOIN work_orders w ON w.id = l.work_order_id "
            "WHERE l.work_order_id = ? ORDER BY l.recorded_at, l.id",
            (work_order_id,),
        )
        return [labour_from_row(row) for row in rows]

    def get(self, line_id: str) -> LabourLine:
        parse_id(line_id, LABOUR_PREFIX)
        row = self._database.query_one(
            "SELECT l.id, l.work_order_id, l.technician, l.rate_class, l.hours_hundredths, "
            "l.rate_minor, l.performed_on, l.note, l.recorded_at, w.currency "
            "FROM work_order_labour l JOIN work_orders w ON w.id = l.work_order_id "
            "WHERE l.id = ?",
            (line_id,),
        )
        if row is None:
            raise NotFoundError("no such labour line", line_id=line_id)
        return labour_from_row(row)

    def delete(self, line_id: str) -> None:
        self._database.execute("DELETE FROM work_order_labour WHERE id = ?", (line_id,))

    def total_hundredths(self, work_order_id: str) -> int:
        """Booked hours for a job, summed by the database."""
        return int(
            self._database.scalar(
                "SELECT coalesce(sum(hours_hundredths), 0) FROM work_order_labour "
                "WHERE work_order_id = ?",
                (work_order_id,),
            )
            or 0
        )


class PartLineRepository:
    """Reads and writes the `work_order_parts` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, line: PartLine) -> PartLine:
        try:
            self._database.execute(
                "INSERT INTO work_order_parts (id, work_order_id, part_id, quantity, "
                "unit_price_minor, unit_cost_minor, note, recorded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    line.id,
                    line.work_order_id,
                    line.part_id,
                    line.quantity,
                    line.unit_price.minor,
                    line.unit_cost.minor,
                    line.note,
                    line.recorded_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="part line", detail=f"work order {line.work_order_id}"
            ) from failure
        return line

    def get(self, line_id: str) -> PartLine:
        parse_id(line_id, PART_LINE_PREFIX)
        row = self._database.query_one(
            "SELECT p.id, p.work_order_id, p.part_id, p.quantity, p.unit_price_minor, "
            "p.unit_cost_minor, p.note, p.recorded_at, w.currency "
            "FROM work_order_parts p JOIN work_orders w ON w.id = p.work_order_id "
            "WHERE p.id = ?",
            (line_id,),
        )
        if row is None:
            raise NotFoundError("no such part line", line_id=line_id)
        return part_line_from_row(row)

    def save(self, line: PartLine) -> PartLine:
        """Write the quantity of an existing part line."""
        self._database.execute(
            "UPDATE work_order_parts SET quantity = ? WHERE id = ?", (line.quantity, line.id)
        )
        return self.get(line.id)

    def delete(self, line_id: str) -> None:
        self._database.execute("DELETE FROM work_order_parts WHERE id = ?", (line_id,))

    def list_for(self, work_order_id: str) -> list[PartLine]:
        parse_id(work_order_id, WORK_ORDER_PREFIX)
        rows = self._database.query(
            "SELECT p.id, p.work_order_id, p.part_id, p.quantity, p.unit_price_minor, "
            "p.unit_cost_minor, p.note, p.recorded_at, w.currency "
            "FROM work_order_parts p JOIN work_orders w ON w.id = p.work_order_id "
            "WHERE p.work_order_id = ? ORDER BY p.recorded_at, p.id",
            (work_order_id,),
        )
        return [part_line_from_row(row) for row in rows]


__all__ = ["LabourLineRepository", "PartLineRepository", "QuotationRepository"]
