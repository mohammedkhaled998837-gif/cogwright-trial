"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.domain.equipment import EquipmentService
from cogwright.domain.imports.batch import IGNORED_COLUMNS, ImportResult, _run_batch
from cogwright.domain.workorders import WorkOrderService
from cogwright.specs.clock import Clock
from cogwright.specs.enums import Priority, parse_enum
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database

WORK_ORDER_REQUIRED_COLUMNS = ("serial_number",)
WORK_ORDER_OPTIONAL_COLUMNS = ("priority", "reported_fault")
WORK_ORDER_COLUMNS = WORK_ORDER_REQUIRED_COLUMNS + WORK_ORDER_OPTIONAL_COLUMNS


class WorkOrderImportService(Service):
    """Opens a batch of jobs from a list of machines that came in.

    Only the opening is imported: a job's later states are earned by findings, a
    diagnosis and the release gate, so a spreadsheet cannot put a job there.
    """

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._orders = WorkOrderService(database, clock, audit)
        self._equipment = EquipmentService(database, clock, audit)

    def check_columns(self, columns: list[str]) -> None:
        normalised = [column.strip().lower() for column in columns]
        unknown = sorted(set(normalised) - set(WORK_ORDER_COLUMNS) - set(IGNORED_COLUMNS))
        if unknown:
            raise ValidationError(
                "the file has columns Cogwright does not recognise",
                unknown=unknown,
                known=list(WORK_ORDER_COLUMNS),
            )
        missing = [column for column in WORK_ORDER_REQUIRED_COLUMNS if column not in normalised]
        if missing:
            raise ValidationError("the file is missing required columns", missing=missing)

    def import_work_orders(self, *, actor: str, rows: list[dict[str, str]]) -> ImportResult:
        """Open every job, or none of them."""
        actor = self.require_actor(actor)
        if not rows:
            return ImportResult(imported=0)
        self.check_columns(list(rows[0]))

        def land(_: int, row: dict[str, str]) -> None:
            cleaned = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
            unit = self._equipment.unit_by_serial(cleaned["serial_number"])
            priority = cleaned.get("priority", "")
            self._orders.open(
                actor=actor,
                unit_id=unit.id,
                reported_fault=cleaned.get("reported_fault", ""),
                priority=Priority.NORMAL
                if not priority
                else parse_enum(Priority, priority, field="priority"),
            )

        return _run_batch(self.database, rows, land)
