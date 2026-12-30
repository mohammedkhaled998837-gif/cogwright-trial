"""Work order persistence, and the counter that numbers them.

Numbers are allocated inside the caller's transaction: the sequence row is read and
incremented under the same lock that inserts the work order, so two clerks cannot
be handed the same number.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence

from cogwright.specs.enums import DefectCode, Priority, Severity, WarrantyOutcome, WorkOrderState
from cogwright.specs.errors import ConflictError, NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records.work import WORK_ORDER_PREFIX, IntakeFinding, WorkOrder
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_LIST_ORDERS = """
    SELECT id, number, customer_id, site_id, unit_id, state, priority,
           warranty_outcome, currency, reported_fault, opened_at, held_from_state,
           closed_at, created_at, updated_at
      FROM work_orders
     WHERE (? IS NULL OR state = ?)
       AND (? IS NULL OR customer_id = ?)
     ORDER BY opened_at DESC, number DESC LIMIT ? OFFSET ?
"""

_ORDER_COLUMNS = (
    "id, number, customer_id, site_id, unit_id, state, priority, warranty_outcome, currency, "
    "reported_fault, opened_at, held_from_state, closed_at, created_at, updated_at"
)
_FINDING_COLUMNS = "id, work_order_id, defect_code, severity, description, recorded_at, recorded_by"


def work_order_from_row(row: sqlite3.Row) -> WorkOrder:
    held = row["held_from_state"]
    closed = row["closed_at"]
    return WorkOrder(
        id=str(row["id"]),
        number=str(row["number"]),
        customer_id=str(row["customer_id"]),
        site_id=str(row["site_id"]),
        unit_id=str(row["unit_id"]),
        state=WorkOrderState(str(row["state"])),
        priority=Priority(str(row["priority"])),
        warranty_outcome=WarrantyOutcome(str(row["warranty_outcome"])),
        currency=str(row["currency"]),
        reported_fault=str(row["reported_fault"]),
        opened_at=str(row["opened_at"]),
        held_from_state=None if held is None else WorkOrderState(str(held)),
        closed_at=None if closed is None else str(closed),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def finding_from_row(row: sqlite3.Row) -> IntakeFinding:
    return IntakeFinding(
        id=str(row["id"]),
        work_order_id=str(row["work_order_id"]),
        defect_code=DefectCode(str(row["defect_code"])),
        severity=Severity(str(row["severity"])),
        description=str(row["description"]),
        recorded_at=str(row["recorded_at"]),
        recorded_by=str(row["recorded_by"]),
    )


class SequenceRepository:
    """Named counters, allocated inside the caller's transaction."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def next(self, name: str) -> int:
        """Take the next value, or raise when the counter does not exist."""
        row = self._database.query_one("SELECT next_value FROM sequences WHERE name = ?", (name,))
        if row is None:
            raise NotFoundError("no such sequence", name=name)
        value = int(row["next_value"])
        self._database.execute(
            "UPDATE sequences SET next_value = ? WHERE name = ?", (value + 1, name)
        )
        return value

    def peek(self, name: str) -> int:
        row = self._database.query_one("SELECT next_value FROM sequences WHERE name = ?", (name,))
        if row is None:
            raise NotFoundError("no such sequence", name=name)
        return int(row["next_value"])


class WorkOrderRepository:
    """Reads and writes the `work_orders` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, order: WorkOrder) -> WorkOrder:
        try:
            self._database.execute(
                "INSERT INTO work_orders (id, number, customer_id, site_id, unit_id, state, "
                "priority, warranty_outcome, currency, reported_fault, opened_at, held_from_state, "
                "closed_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?)",
                (
                    order.id,
                    order.number,
                    order.customer_id,
                    order.site_id,
                    order.unit_id,
                    order.state.value,
                    order.priority.value,
                    order.warranty_outcome.value,
                    order.currency,
                    order.reported_fault,
                    order.opened_at,
                    None if order.held_from_state is None else order.held_from_state.value,
                    order.closed_at,
                    order.created_at,
                    order.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="work order", detail=f"number {order.number}"
            ) from failure
        return order

    def get(self, work_order_id: str) -> WorkOrder:
        parse_id(work_order_id, WORK_ORDER_PREFIX)
        row = self._database.query_one(
            "SELECT id, number, customer_id, site_id, unit_id, state, priority, "
            "warranty_outcome, currency, reported_fault, opened_at, held_from_state, closed_at, "
            "created_at, updated_at FROM work_orders WHERE id = ?",
            (work_order_id,),
        )
        if row is None:
            raise NotFoundError("no such work order", work_order_id=work_order_id)
        return work_order_from_row(row)

    def by_number(self, number: str) -> WorkOrder:
        row = self._database.query_one(
            "SELECT id, number, customer_id, site_id, unit_id, state, priority, "
            "warranty_outcome, currency, reported_fault, opened_at, held_from_state, closed_at, "
            "created_at, updated_at FROM work_orders WHERE number = ?",
            (number.strip(),),
        )
        if row is None:
            raise NotFoundError("no such work order", number=number)
        return work_order_from_row(row)

    def open_for_unit(self, unit_id: str) -> WorkOrder | None:
        """The open work order for a unit, if one exists."""
        row = self._database.query_one(
            "SELECT id, number, customer_id, site_id, unit_id, state, priority, "
            "warranty_outcome, currency, reported_fault, opened_at, held_from_state, closed_at, "
            "created_at, "
            "updated_at FROM work_orders WHERE unit_id = ? AND state NOT IN ('closed', "
            "'cancelled') ORDER BY opened_at DESC LIMIT 1",
            (unit_id,),
        )
        return None if row is None else work_order_from_row(row)

    def list(
        self,
        *,
        state: WorkOrderState | None = None,
        customer_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[WorkOrder]:
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        if offset < 0:
            raise ValidationError("offset must not be negative", offset=offset)
        wanted_state = None if state is None else state.value
        rows = self._database.query(
            _LIST_ORDERS,
            (wanted_state, wanted_state, customer_id, customer_id, limit, offset),
        )
        return [work_order_from_row(row) for row in rows]

    def list_for_unit(self, unit_id: str, *, limit: int = 100) -> Sequence[WorkOrder]:
        """Every job ever opened on one machine, newest first."""
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, number, customer_id, site_id, unit_id, state, priority, "
            "warranty_outcome, currency, reported_fault, opened_at, held_from_state, closed_at, "
            "created_at, updated_at FROM work_orders WHERE unit_id = ? ORDER BY opened_at DESC, "
            "number DESC LIMIT ?",
            (unit_id, limit),
        )
        return [work_order_from_row(row) for row in rows]

    def count(self, *, state: WorkOrderState | None = None) -> int:
        if state is None:
            return int(self._database.scalar("SELECT count(*) FROM work_orders") or 0)
        return int(
            self._database.scalar(
                "SELECT count(*) FROM work_orders WHERE state = ?", (state.value,)
            )
            or 0
        )

    def save(self, order: WorkOrder) -> WorkOrder:
        try:
            self._database.execute(
                """
                UPDATE work_orders
                   SET state = ?, priority = ?, warranty_outcome = ?, reported_fault = ?,
                       held_from_state = ?, closed_at = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    order.state.value,
                    order.priority.value,
                    order.warranty_outcome.value,
                    order.reported_fault,
                    None if order.held_from_state is None else order.held_from_state.value,
                    order.closed_at,
                    order.updated_at,
                    order.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="work order", detail=f"id {order.id}"
            ) from failure
        return self.get(order.id)


class IntakeFindingRepository:
    """Reads and writes the `intake_findings` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, finding: IntakeFinding) -> IntakeFinding:
        try:
            self._database.execute(
                "INSERT INTO intake_findings (id, work_order_id, defect_code, severity, "
                "description, recorded_at, recorded_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    finding.id,
                    finding.work_order_id,
                    finding.defect_code.value,
                    finding.severity.value,
                    finding.description,
                    finding.recorded_at,
                    finding.recorded_by,
                ),
            )
        except StorageError as failure:
            error = as_domain_error(
                failure,
                entity="intake finding",
                detail=f"work order {finding.work_order_id} code {finding.defect_code.value}",
            )
            if isinstance(error, ConflictError):
                raise ConflictError(
                    "that finding is already recorded on this work order",
                    work_order_id=finding.work_order_id,
                    defect_code=finding.defect_code.value,
                ) from failure
            raise error from failure
        return finding

    def list_for(self, work_order_id: str) -> list[IntakeFinding]:
        parse_id(work_order_id, WORK_ORDER_PREFIX)
        rows = self._database.query(
            "SELECT id, work_order_id, defect_code, severity, description, recorded_at, "
            "recorded_by FROM intake_findings WHERE work_order_id = ? ORDER BY recorded_at, id",
            (work_order_id,),
        )
        return [finding_from_row(row) for row in rows]

    def count_for(self, work_order_id: str) -> int:
        return int(
            self._database.scalar(
                "SELECT count(*) FROM intake_findings WHERE work_order_id = ?", (work_order_id,)
            )
            or 0
        )

    def severities_for(self, work_order_id: str) -> dict[str, int]:
        """How many findings of each severity, counted by the database."""
        rows = self._database.query(
            "SELECT severity, count(*) AS total FROM intake_findings "
            "WHERE work_order_id = ? GROUP BY severity",
            (work_order_id,),
        )
        return {str(row["severity"]): int(row["total"]) for row in rows}
