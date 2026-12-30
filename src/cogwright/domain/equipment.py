"""Equipment rules: the serialised machine, its hours and its status.

Three rules carry most of the weight:

* **Running hours never go backwards.** A meter reading below the stored one is a
  bookkeeping error, not a correction, so it is refused rather than clamped.
* **Status moves along a fixed graph.** A scrapped unit cannot come back into
  service; a unit in the shop is not in service at the site.
* **The service interval comes from the model.** The due point is a fact about the
  design, so it is read from the model and never typed per unit.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

from cogwright.domain.base import Service
from cogwright.domain.unit_rules import refuse_a_scrapped_unit
from cogwright.specs.clock import Clock
from cogwright.specs.enums import UnitStatus
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import new_id
from cogwright.specs.records import MODEL_PREFIX, UNIT_PREFIX, EquipmentModel, EquipmentUnit
from cogwright.store.audit import AuditTrail
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.equipment import EquipmentModelRepository, EquipmentUnitRepository
from cogwright.store.sites import SiteRepository

MODEL_ENTITY = "equipment_model"
UNIT_ENTITY = "equipment_unit"

#: Which status changes are physically meaningful.
ALLOWED_TRANSITIONS: dict[UnitStatus, frozenset[UnitStatus]] = {
    UnitStatus.IN_SERVICE: frozenset({UnitStatus.IN_SHOP, UnitStatus.STORED, UnitStatus.SCRAPPED}),
    UnitStatus.IN_SHOP: frozenset({UnitStatus.IN_SERVICE, UnitStatus.STORED, UnitStatus.SCRAPPED}),
    UnitStatus.STORED: frozenset({UnitStatus.IN_SERVICE, UnitStatus.IN_SHOP, UnitStatus.SCRAPPED}),
    UnitStatus.SCRAPPED: frozenset(),
}


class EquipmentService(Service):
    """Registers models and units, and keeps the unit's counters honest."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._models = EquipmentModelRepository(database)
        self._units = EquipmentUnitRepository(database)
        self._sites = SiteRepository(database)
        self._customers = CustomerRepository(database)

    # -- models -----------------------------------------------------------
    def register_model(
        self,
        *,
        actor: str,
        manufacturer: str,
        model_code: str,
        service_interval: Hours,
        rated_power_watts: int = 0,
        rated_speed_rpm: int = 0,
        bearing_bore_hundredths_mm: int = 0,
    ) -> EquipmentModel:
        actor = self.require_actor(actor)
        with self.database.transaction():
            if self._models.find_by_code(model_code) is not None:
                raise RuleViolationError(
                    "a model with that code is already registered", model_code=model_code
                )
            stamp = self.stamp()
            model = EquipmentModel(
                id=new_id(MODEL_PREFIX),
                manufacturer=manufacturer,
                model_code=model_code,
                rated_power_watts=rated_power_watts,
                rated_speed_rpm=rated_speed_rpm,
                bearing_bore_hundredths_mm=bearing_bore_hundredths_mm,
                service_interval=service_interval,
                created_at=stamp,
                updated_at=stamp,
            )
            self._models.add(model)
            self.record(
                actor=actor,
                action="equipment_model.register",
                entity=MODEL_ENTITY,
                entity_id=model.id,
                payload={"model_code": model.model_code, "manufacturer": model.manufacturer},
            )
        return model

    def model(self, model_id: str) -> EquipmentModel:
        return self._models.get(model_id)

    def model_by_code(self, model_code: str) -> EquipmentModel:
        model = self._models.find_by_code(model_code)
        if model is None:
            raise RuleViolationError("no model with that code", model_code=model_code)
        return model

    def models(self, *, limit: int = 100) -> list[EquipmentModel]:
        return self._models.list(limit=limit)

    # -- units ------------------------------------------------------------
    def register_unit(
        self,
        *,
        actor: str,
        model_id: str,
        site_id: str,
        serial_number: str,
        tag: str = "",
        commissioned_at: str | None = None,
        warranty_months: int = 0,
    ) -> EquipmentUnit:
        actor = self.require_actor(actor)
        with self.database.transaction():
            self._models.get(model_id)
            site = self._sites.get(site_id)
            self._customers.get(site.customer_id)
            if self._units.find_by_serial(serial_number) is not None:
                raise RuleViolationError(
                    "a unit with that serial number is already registered",
                    serial_number=serial_number,
                )
            stamp = self.stamp()
            unit = EquipmentUnit(
                id=new_id(UNIT_PREFIX),
                model_id=model_id,
                site_id=site_id,
                serial_number=serial_number,
                tag=tag,
                status=UnitStatus.IN_SERVICE,
                commissioned_at=commissioned_at,
                warranty_months=warranty_months,
                created_at=stamp,
                updated_at=stamp,
            )
            self._units.add(unit)
            self.record(
                actor=actor,
                action="equipment_unit.register",
                entity=UNIT_ENTITY,
                entity_id=unit.id,
                payload={"serial_number": unit.serial_number, "site_id": site_id},
            )
        return unit

    def unit(self, unit_id: str) -> EquipmentUnit:
        return self._units.get(unit_id)

    def unit_by_serial(self, serial_number: str) -> EquipmentUnit:
        unit = self._units.find_by_serial(serial_number)
        if unit is None:
            raise RuleViolationError("no unit with that serial number", serial_number=serial_number)
        return unit

    def units_at_site(self, site_id: str, *, limit: int = 100) -> list[EquipmentUnit]:
        return self._units.list_for_site(site_id, limit=limit)

    def units_of_model(self, model_id: str, *, limit: int = 100) -> list[EquipmentUnit]:
        return self._units.list_for_model(model_id, limit=limit)

    def record_running_hours(self, unit_id: str, *, actor: str, reading: Hours) -> EquipmentUnit:
        """Set the meter reading, refusing anything that goes backwards."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._units.get(unit_id)
            refuse_a_scrapped_unit(status=current.status.value, action="metered", unit_id=unit_id)
            if reading < current.running:
                raise RuleViolationError(
                    "a meter reading cannot be lower than the last one",
                    unit_id=unit_id,
                    previous=current.running.render(),
                    reading=reading.render(),
                )
            updated = replace(current, running=reading, updated_at=self.stamp())
            self._units.save(updated)
            self.record(
                actor=actor,
                action="equipment_unit.meter",
                entity=UNIT_ENTITY,
                entity_id=unit_id,
                payload={"previous": current.running.render(), "reading": reading.render()},
            )
        return updated

    def change_status(self, unit_id: str, *, actor: str, status: UnitStatus) -> EquipmentUnit:
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._units.get(unit_id)
            if status is current.status:
                raise RuleViolationError(
                    "the unit is already in that status",
                    unit_id=unit_id,
                    status=status.value,
                )
            allowed = ALLOWED_TRANSITIONS[current.status]
            if status not in allowed:
                raise RuleViolationError(
                    "that status change is not allowed",
                    unit_id=unit_id,
                    from_status=current.status.value,
                    to_status=status.value,
                    allowed=sorted(member.value for member in allowed),
                )
            updated = replace(current, status=status, updated_at=self.stamp())
            self._units.save(updated)
            self.record(
                actor=actor,
                action="equipment_unit.status",
                entity=UNIT_ENTITY,
                entity_id=unit_id,
                payload={"from": current.status.value, "to": status.value},
            )
        return updated

    def relocate(self, unit_id: str, *, actor: str, site_id: str) -> EquipmentUnit:
        """Move a unit to another site of the same customer or of another one."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._units.get(unit_id)
            target = self._sites.get(site_id)
            self._customers.get(target.customer_id)
            refuse_a_scrapped_unit(status=current.status.value, action="relocated", unit_id=unit_id)
            if current.site_id == site_id:
                raise RuleViolationError("the unit is already at that site", unit_id=unit_id)
            updated = replace(current, site_id=site_id, updated_at=self.stamp())
            self.database.execute(
                "UPDATE equipment_units SET site_id = ?, updated_at = ? WHERE id = ?",
                (site_id, updated.updated_at, unit_id),
            )
            self.record(
                actor=actor,
                action="equipment_unit.relocate",
                entity=UNIT_ENTITY,
                entity_id=unit_id,
                payload={"from_site": current.site_id, "to_site": site_id},
            )
        return updated

    def warranties_ending(self, *, within_days: int = 90) -> list[dict[str, str]]:
        """The units whose warranty runs out inside the window, soonest first.

        A warranty ending is a conversation the shop wants to have before it ends, not after, so
        the list is counted in the shop's calendar days from today. A unit already out of
        warranty is left out: the conversation is a different one by then.
        """
        if within_days < 0:
            raise ValidationError("within_days must not be negative", within_days=within_days)
        today = self.clock.today()
        horizon = today + timedelta(days=within_days)
        ending: list[dict[str, str]] = []
        for row in self._units.with_warranty():
            ends_on = date.fromisoformat(str(row["warranty_ends_on"]))
            if today <= ends_on <= horizon:
                ending.append(
                    {
                        "serial_number": str(row["serial_number"]),
                        "tag": str(row["tag"] or ""),
                        "site_code": str(row["site_code"]),
                        "ends_on": ends_on.isoformat(),
                    }
                )
        return ending

    def warranties_ending_by_site(self, *, within_days: int = 90) -> list[dict[str, object]]:
        """The units coming out of warranty, counted per site, the soonest ending first.

        The per-unit list is a set of calls; this is the list of addresses to visit, with the
        number of machines at each and the first date the cover runs out.
        """
        grouped: dict[str, list[dict[str, str]]] = {}
        for row in self.warranties_ending(within_days=within_days):
            grouped.setdefault(row["site_code"], []).append(row)
        sites: list[dict[str, object]] = [
            {
                "site_code": site_code,
                "units": len(rows),
                "soonest_ends_on": min(row["ends_on"] for row in rows),
                "serials": sorted(row["serial_number"] for row in rows),
            }
            for site_code, rows in grouped.items()
        ]
        return sorted(sites, key=lambda row: (str(row["soonest_ends_on"]), str(row["site_code"])))

    def service_due_at(self, unit_id: str) -> Hours:
        """The next service point on the meter.

        Intervals are cumulative, not rolling: a model serviced every 4000 hours is
        serviced at 4000, 8000 and 12000 meter hours. A unit sitting exactly on a
        service point is due at the next one, because the work that got it there is
        what the service record will show.
        """
        unit = self._units.get(unit_id)
        model = self._models.get(unit.model_id)
        interval = model.service_interval.hundredths
        completed = unit.running.hundredths // interval
        return Hours((completed + 1) * interval)

    def unit_register(self, *, site_code: str | None = None) -> list[dict[str, object]]:
        """The unit register: every machine on the books with the site it stands at.

        Sorted by site and serial, because the list is read against a site visit: the machines at
        one address are the ones somebody walks past.
        """
        rows = self._units.listing(site_code=site_code)
        return [
            {
                "serial_number": str(row["serial_number"]),
                "tag": str(row["tag"] or ""),
                "site_code": str(row["site_code"]),
                "status": str(row["status"]),
                "running": Hours(int(str(row["running_hundredths_hours"]))).render(),
            }
            for row in rows
        ]

    def services_due_within(self, *, hours: int = 200) -> list[dict[str, object]]:
        """The units whose next service falls inside the next so many running hours.

        A service is due on the meter, not on the calendar, so the window is hours of running
        time. A unit already past its service point is listed with nothing left: the list is
        there to get the work booked, and a machine that is overdue is the first call.
        """
        if hours < 0:
            raise ValidationError("hours must not be negative", hours=hours)
        window = Hours(hours * 100)
        due: list[dict[str, object]] = []
        for unit in self._units.all_units():
            if unit.status is not UnitStatus.IN_SERVICE:
                continue
            remaining = Hours(self.service_due_at(unit.id).hundredths - unit.running.hundredths)
            if remaining.hundredths <= window.hundredths:
                due.append(
                    {
                        "serial_number": unit.serial_number,
                        "running": unit.running.render(),
                        "next_service": self.service_due_at(unit.id).render(),
                        "remaining": max(0, remaining.hundredths // 100),
                    }
                )
        due.sort(key=lambda row: int(str(row["remaining"])))
        return due

    def service_remaining(self, unit_id: str) -> Hours:
        """How much running time is left before the next service is due."""
        unit = self._units.get(unit_id)
        return Hours(self.service_due_at(unit_id).hundredths - unit.running.hundredths)
