"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.domain.condition import ConditionService
from cogwright.domain.imports.batch import (
    IGNORED_COLUMNS,
    ImportResult,
    _day,
    _run_batch,
    _thousandths,
)
from cogwright.specs.clock import Clock
from cogwright.specs.enums import MeasurementKind, parse_enum
from cogwright.specs.errors import NotFoundError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.equipment import EquipmentUnitRepository
from cogwright.store.workorders import WorkOrderRepository

READING_REQUIRED_COLUMNS = ("serial_number", "kind", "value", "taken_at")
READING_OPTIONAL_COLUMNS = ("taken_by", "tool_serial", "work_order", "note")
READING_COLUMNS = READING_REQUIRED_COLUMNS + READING_OPTIONAL_COLUMNS


class ReadingImportService(Service):
    """Imports condition readings, refusing the whole file if any row is bad."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._conditions = ConditionService(database, clock, audit)
        self._units = EquipmentUnitRepository(database)
        self._orders = WorkOrderRepository(database)

    def check_columns(self, columns: list[str]) -> None:
        normalised = [column.strip().lower() for column in columns]
        unknown = sorted(set(normalised) - set(READING_COLUMNS) - set(IGNORED_COLUMNS))
        if unknown:
            raise ValidationError(
                "the file has columns Cogwright does not recognise",
                unknown=unknown,
                known=list(READING_COLUMNS),
            )
        missing = [column for column in READING_REQUIRED_COLUMNS if column not in normalised]
        if missing:
            raise ValidationError("the file is missing required columns", missing=missing)

    def import_readings(self, *, actor: str, rows: list[dict[str, str]]) -> ImportResult:
        """Import every reading, or none of them."""
        actor = self.require_actor(actor)
        if not rows:
            return ImportResult(imported=0)
        self.check_columns(list(rows[0]))

        def land(_: int, row: dict[str, str]) -> None:
            cleaned = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
            unit = self._units.find_by_serial(cleaned["serial_number"])
            if unit is None:
                raise NotFoundError(
                    "no unit with that serial number", serial_number=cleaned["serial_number"]
                )
            number = cleaned.get("work_order", "")
            order = self._orders.by_number(number) if number else None
            self._conditions.record_reading(
                unit.id,
                actor=cleaned.get("taken_by") or actor,
                kind=parse_enum(MeasurementKind, cleaned["kind"], field="kind"),
                value_milli=_thousandths(cleaned["value"]),
                taken_at=_day(cleaned["taken_at"]),
                tool_serial=cleaned.get("tool_serial") or None,
                work_order_id=None if order is None else order.id,
                note=cleaned.get("note", ""),
            )

        return _run_batch(self.database, rows, land)
