"""Condition reading persistence."""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import MeasurementKind
from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records.condition import ConditionReading
from cogwright.specs.records.work import WORK_ORDER_PREFIX
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error


def reading_from_row(row: sqlite3.Row) -> ConditionReading:
    tool = row["tool_id"]
    work_order = row["work_order_id"]
    return ConditionReading(
        id=str(row["id"]),
        unit_id=str(row["unit_id"]),
        kind=MeasurementKind(str(row["kind"])),
        value_milli=int(row["value_milli"]),
        taken_at=str(row["taken_at"]),
        taken_by=str(row["taken_by"]),
        tool_id=None if tool is None else str(tool),
        work_order_id=None if work_order is None else str(work_order),
        note=str(row["note"]),
    )


class ConditionRepository:
    """Reads and writes the `condition_readings` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, reading: ConditionReading) -> ConditionReading:
        try:
            self._database.execute(
                "INSERT INTO condition_readings (id, unit_id, kind, value_milli, taken_at, "
                "taken_by, tool_id, work_order_id, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    reading.id,
                    reading.unit_id,
                    reading.kind.value,
                    reading.value_milli,
                    reading.taken_at,
                    reading.taken_by,
                    reading.tool_id,
                    reading.work_order_id,
                    reading.note,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="condition reading", detail=f"unit {reading.unit_id}"
            ) from failure
        return reading

    def list_for_unit(
        self, unit_id: str, *, kind: MeasurementKind | None = None, limit: int = 100
    ) -> list[ConditionReading]:
        parse_id(unit_id, "unit")
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        if kind is None:
            rows = self._database.query(
                "SELECT id, unit_id, kind, value_milli, taken_at, taken_by, tool_id, "
                "work_order_id, note FROM condition_readings WHERE unit_id = ? "
                "ORDER BY taken_at DESC LIMIT ?",
                (unit_id, limit),
            )
        else:
            rows = self._database.query(
                "SELECT id, unit_id, kind, value_milli, taken_at, taken_by, tool_id, "
                "work_order_id, note FROM condition_readings "
                "WHERE unit_id = ? AND kind = ? ORDER BY taken_at DESC LIMIT ?",
                (unit_id, kind.value, limit),
            )
        return [reading_from_row(row) for row in rows]

    def latest_per_kind(self, unit_id: str) -> list[ConditionReading]:
        """The newest reading of each kind on a unit, in one statement."""
        parse_id(unit_id, "unit")
        rows = self._database.query(
            """
            SELECT r.id, r.unit_id, r.kind, r.value_milli, r.taken_at, r.taken_by,
                   r.tool_id, r.work_order_id, r.note
              FROM condition_readings r
              JOIN (
                    SELECT kind, max(taken_at) AS newest
                      FROM condition_readings
                     WHERE unit_id = ?
                     GROUP BY kind
                   ) latest
                ON latest.kind = r.kind AND latest.newest = r.taken_at
             WHERE r.unit_id = ?
             ORDER BY r.kind
            """,
            (unit_id, unit_id),
        )
        return [reading_from_row(row) for row in rows]

    def trend(self, unit_id: str, kind: MeasurementKind) -> list[ConditionReading]:
        """One kind of reading on a unit, oldest first, so a drift is visible."""
        parse_id(unit_id, "unit")
        rows = self._database.query(
            "SELECT id, unit_id, kind, value_milli, taken_at, taken_by, tool_id, "
            "work_order_id, note FROM condition_readings "
            "WHERE unit_id = ? AND kind = ? ORDER BY taken_at, id",
            (unit_id, kind.value),
        )
        return [reading_from_row(row) for row in rows]

    def latest_readings_by_unit(self) -> list[sqlite3.Row]:
        """The newest reading of each kind on every unit, with its customer."""
        return self._database.query(
            """
            SELECT u.id AS unit_id, u.serial_number, c.code AS customer_code,
                   c.name AS customer_name, s.code AS site_code,
                   m.manufacturer AS manufacturer, m.model_code AS model_code,
                   u.commissioned_at, u.warranty_months,
                   r.kind, r.value_milli, r.taken_at
              FROM condition_readings r
              JOIN equipment_units u ON u.id = r.unit_id
              JOIN equipment_models m ON m.id = u.model_id
              JOIN sites s ON s.id = u.site_id
              JOIN customers c ON c.id = s.customer_id
             WHERE r.taken_at = (
                    SELECT max(r2.taken_at)
                      FROM condition_readings r2
                     WHERE r2.unit_id = r.unit_id AND r2.kind = r.kind
                   )
             ORDER BY c.code, u.serial_number, r.kind
            """
        )

    def units_with_latest_reading(self) -> list[sqlite3.Row]:
        """One row per monitored unit: its serial, customer and newest reading."""
        return self._database.query(
            """
            SELECT u.id AS unit_id, u.serial_number, c.code AS customer_code,
                   max(r.taken_at) AS newest
              FROM condition_readings r
              JOIN equipment_units u ON u.id = r.unit_id
              JOIN sites s ON s.id = u.site_id
              JOIN customers c ON c.id = s.customer_id
             GROUP BY u.id
             ORDER BY newest
            """
        )

    def for_work_order(self, work_order_id: str) -> list[ConditionReading]:
        """The readings taken under one job, oldest first."""
        parse_id(work_order_id, WORK_ORDER_PREFIX)
        rows = self._database.query(
            "SELECT id, unit_id, kind, value_milli, taken_at, taken_by, tool_id, "
            "work_order_id, note FROM condition_readings "
            "WHERE work_order_id = ? ORDER BY taken_at, id",
            (work_order_id,),
        )
        return [reading_from_row(row) for row in rows]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM condition_readings") or 0)

    def unit_row(self, unit_id: str) -> sqlite3.Row:
        """A unit's serial and customer code, for a condition report."""
        parse_id(unit_id, "unit")
        row = self._database.query_one(
            """
            SELECT u.id AS unit_id, u.serial_number, u.tag, u.status,
                   c.code AS customer_code
              FROM equipment_units u
              JOIN sites s ON s.id = u.site_id
              JOIN customers c ON c.id = s.customer_id
             WHERE u.id = ?
            """,
            (unit_id,),
        )
        if row is None:
            raise NotFoundError("no such unit", unit_id=unit_id)
        return row

    def units_with_readings(self) -> list[sqlite3.Row]:
        """One row per unit that has at least one reading, with its serial and customer."""
        return self._database.query(
            """
            SELECT u.id AS unit_id, u.serial_number, u.tag, c.code AS customer_code
              FROM equipment_units u
              JOIN sites s ON s.id = u.site_id
              JOIN customers c ON c.id = s.customer_id
             WHERE EXISTS (SELECT 1 FROM condition_readings r WHERE r.unit_id = u.id)
             ORDER BY u.serial_number
            """
        )
