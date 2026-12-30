"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.domain.customers import CustomerService
from cogwright.domain.equipment import EquipmentService
from cogwright.domain.imports.batch import IGNORED_COLUMNS, ImportResult, _run_batch
from cogwright.domain.sites import SiteService
from cogwright.specs.clock import Clock
from cogwright.specs.enums import UnitStatus, parse_enum
from cogwright.specs.errors import NotFoundError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database

UNIT_REQUIRED_COLUMNS = ("serial_number", "model_code", "customer_code", "site_code")
UNIT_OPTIONAL_COLUMNS = ("tag", "commissioned_at", "warranty_months", "status", "running_hours")
UNIT_COLUMNS = UNIT_REQUIRED_COLUMNS + UNIT_OPTIONAL_COLUMNS


class UnitImportService(Service):
    """Imports serialised units, refusing the whole file if any row is bad."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._equipment = EquipmentService(database, clock, audit)
        self._sites = SiteService(database, clock, audit)
        self._customers = CustomerService(database, clock, audit)

    def check_columns(self, columns: list[str]) -> None:
        normalised = [column.strip().lower() for column in columns]
        unknown = sorted(set(normalised) - set(UNIT_COLUMNS) - set(IGNORED_COLUMNS))
        if unknown:
            raise ValidationError(
                "the file has columns Cogwright does not recognise",
                unknown=unknown,
                known=list(UNIT_COLUMNS),
            )
        missing = [column for column in UNIT_REQUIRED_COLUMNS if column not in normalised]
        if missing:
            raise ValidationError("the file is missing required columns", missing=missing)

    def import_units(self, *, actor: str, rows: list[dict[str, str]]) -> ImportResult:
        """Import every unit, or none of them."""
        actor = self.require_actor(actor)
        if not rows:
            return ImportResult(imported=0)
        self.check_columns(list(rows[0]))

        def land(_: int, row: dict[str, str]) -> None:
            cleaned = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
            customer = self._customers.by_code(cleaned["customer_code"])
            site = self._sites.find(customer.id, cleaned["site_code"])
            if site is None:
                raise NotFoundError(
                    "that customer has no site with that code",
                    customer=customer.code,
                    site=cleaned["site_code"],
                )
            model = self._equipment.model_by_code(cleaned["model_code"])
            months = cleaned.get("warranty_months", "")
            unit = self._equipment.register_unit(
                actor=actor,
                model_id=model.id,
                site_id=site.id,
                serial_number=cleaned["serial_number"],
                tag=cleaned.get("tag", ""),
                commissioned_at=cleaned.get("commissioned_at") or None,
                warranty_months=int(months) if months else 0,
            )
            hours = cleaned.get("running_hours", "")
            if hours:
                self._equipment.record_running_hours(
                    unit.id, actor=actor, reading=Hours.parse(hours)
                )
            status = cleaned.get("status", "")
            if status and status != UnitStatus.IN_SERVICE.value:
                self._equipment.change_status(
                    unit.id,
                    actor=actor,
                    status=parse_enum(UnitStatus, status, field="status"),
                )

        return _run_batch(self.database, rows, land)
