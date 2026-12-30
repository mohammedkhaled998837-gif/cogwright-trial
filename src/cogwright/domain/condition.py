"""Condition monitoring: what a reading means, and when it is not evidence.

The thresholds are shop policy, not physics, and they are written down as such. Each
kind of measurement has an alert level (plan the work) and an alarm level (act now);
a kind with no published threshold is recorded but never judged, which is honest
where a threshold would be invented.

Two rules carry the weight:

* a reading taken with an instrument that was out of calibration that day is refused,
  because it is not evidence;
* a unit's condition is the worst level among its *latest* reading of each kind, so an
  old alarm cannot be cleared by a newer reading of a different kind.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from cogwright.domain.base import Service
from cogwright.domain.condition_levels import (
    THRESHOLDS,
    ConditionLevel,
    level_of,
)
from cogwright.domain.unit_rules import refuse_a_scrapped_unit
from cogwright.specs.calendar import add_months
from cogwright.specs.clock import Clock, from_iso
from cogwright.specs.enums import MeasurementKind
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.records.condition import READING_PREFIX, ConditionReading
from cogwright.store.audit import AuditTrail
from cogwright.store.condition import ConditionRepository
from cogwright.store.database import Database
from cogwright.store.tooling import ToolRepository
from cogwright.store.workorders import WorkOrderRepository

ENTITY = "condition_reading"


@dataclass
class _UnitRollup:
    """One unit's worst latest level and its newest reading, gathered per customer and site."""

    customer_code: str
    customer_name: str
    level: ConditionLevel = ConditionLevel.NORMAL
    newest: str = ""
    in_warranty: bool = False
    site_code: str = ""


@dataclass(frozen=True)
class CustomerCondition:
    """One customer's exposure, counted from the latest reading of every unit."""

    customer_code: str
    customer_name: str
    monitored: int
    at_risk: int
    at_alarm: int
    quiet: int
    at_risk_in_warranty: int


@dataclass(frozen=True)
class SiteCondition:
    """One site's exposure: how many units are monitored, at risk, at alarm or gone quiet."""

    customer_code: str
    site_code: str
    monitored: int
    at_risk: int
    at_alarm: int
    quiet: int


@dataclass(frozen=True)
class ModelCondition:
    """One model's exposure: how many of its units are monitored, at risk, at alarm or quiet."""

    manufacturer: str
    model_code: str
    monitored: int
    at_risk: int
    at_alarm: int
    quiet: int


@dataclass(frozen=True)
class UnitCondition:
    """A unit's condition: the worst level among its latest readings."""

    unit_id: str
    serial_number: str
    customer_code: str
    level: ConditionLevel
    readings: tuple[ConditionReading, ...]


@dataclass(frozen=True)
class Trend:
    """One kind of reading on a unit over time, and how far it has moved."""

    serial_number: str
    kind: MeasurementKind
    readings: tuple[ConditionReading, ...]

    @property
    def change(self) -> int:
        """The move from the first reading to the last, in thousandths."""
        if len(self.readings) < 2:
            return 0
        return self.readings[-1].value_milli - self.readings[0].value_milli

    @property
    def rising(self) -> bool:
        """Whether the last reading is worse than the first, in the measurement's terms."""
        return self.change > 0


class ConditionService(Service):
    """Records readings and judges them."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._readings = ConditionRepository(database)
        self._tools = ToolRepository(database)
        self._orders = WorkOrderRepository(database)

    def record_reading(
        self,
        unit_id: str,
        *,
        actor: str,
        kind: MeasurementKind,
        value_milli: int,
        taken_at: str,
        tool_serial: str | None = None,
        work_order_id: str | None = None,
        note: str = "",
    ) -> ConditionReading:
        """Record one measurement, refusing evidence from a lapsed instrument."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            unit = self._readings.unit_row(unit_id)
            refuse_a_scrapped_unit(
                status=str(unit["status"]),
                action="measured",
                serial=str(unit["serial_number"]),
            )
            tool_id = None
            if tool_serial is not None:
                tool = self._tools.by_serial(tool_serial)
                if not tool.is_calibrated_on(taken_at):
                    raise RuleViolationError(
                        "that instrument was out of calibration on the day of the reading",
                        serial=tool.serial,
                        taken_at=taken_at,
                        calibrated_on=tool.calibrated_on,
                    )
                tool_id = tool.id
            if work_order_id is not None:
                order = self._orders.get(work_order_id)
                if order.unit_id != unit_id:
                    raise RuleViolationError(
                        "that job is for a different unit",
                        work_order=order.number,
                        serial=str(unit["serial_number"]),
                    )
            reading = ConditionReading(
                id=new_id(READING_PREFIX),
                unit_id=unit_id,
                kind=kind,
                value_milli=value_milli,
                taken_at=taken_at,
                taken_by=actor,
                tool_id=tool_id,
                work_order_id=work_order_id,
                note=note,
            )
            self._readings.add(reading)
            self.record(
                actor=actor,
                action="condition.record",
                entity=ENTITY,
                entity_id=reading.id,
                payload={
                    "serial": str(unit["serial_number"]),
                    "kind": kind.value,
                    "value": reading.value(),
                    "level": level_of(reading).value,
                },
            )
        return reading

    def readings(
        self, unit_id: str, *, kind: MeasurementKind | None = None, limit: int = 100
    ) -> list[ConditionReading]:
        return self._readings.list_for_unit(unit_id, kind=kind, limit=limit)

    def trend(self, unit_id: str, kind: MeasurementKind) -> Trend:
        """How one kind of measurement has moved on a unit.

        A trend needs two readings to say anything: with one, the change is zero and
        `rising` is false, which is honest rather than a guess.
        """
        row = self._readings.unit_row(unit_id)
        return Trend(
            serial_number=str(row["serial_number"]),
            kind=kind,
            readings=tuple(self._readings.trend(unit_id, kind)),
        )

    def for_work_order(self, work_order_id: str) -> list[ConditionReading]:
        """The readings taken under one job, oldest first."""
        return self._readings.for_work_order(work_order_id)

    def latest(self, unit_id: str) -> list[ConditionReading]:
        return self._readings.latest_per_kind(unit_id)

    def by_site(self, *, days: int = 30) -> list[SiteCondition]:
        """Condition exposure per site, the site with the most at risk first.

        A customer with three plants wants to know which one is the problem, and the
        customer-wide count averages the three into a figure nobody can act on.
        """
        if days < 1:
            raise ValidationError("days must be at least one", days=days)
        cutoff = self.clock.now() - timedelta(days=days)
        rollups: dict[str, _UnitRollup] = {}
        for row in self._readings.latest_readings_by_unit():
            unit_id = str(row["unit_id"])
            rollup = rollups.setdefault(
                unit_id,
                _UnitRollup(
                    customer_code=str(row["customer_code"]),
                    customer_name=str(row["customer_name"]),
                    site_code=str(row["site_code"]),
                    in_warranty=_in_warranty(row, self.clock.now()),
                ),
            )
            level = THRESHOLDS[MeasurementKind(str(row["kind"]))].level_for(int(row["value_milli"]))
            if _rank(level) > _rank(rollup.level):
                rollup.level = level
            rollup.newest = max(rollup.newest, str(row["taken_at"]))
        summaries: dict[tuple[str, str], SiteCondition] = {}
        for rollup in rollups.values():
            key = (rollup.customer_code, rollup.site_code)
            current = summaries.get(key)
            summaries[key] = SiteCondition(
                customer_code=rollup.customer_code,
                site_code=rollup.site_code,
                monitored=(current.monitored if current else 0) + 1,
                at_risk=(current.at_risk if current else 0)
                + (1 if _rank(rollup.level) >= _rank(ConditionLevel.ALERT) else 0),
                at_alarm=(current.at_alarm if current else 0)
                + (1 if rollup.level is ConditionLevel.ALARM else 0),
                quiet=(current.quiet if current else 0)
                + (1 if from_iso(rollup.newest) < cutoff else 0),
            )
        return sorted(
            summaries.values(),
            key=lambda row: (-row.at_risk, -row.at_alarm, row.customer_code, row.site_code),
        )

    def by_model(self, *, days: int = 30) -> list[ModelCondition]:
        """Condition exposure per machine model, the model with the most at risk first.

        The site view says where to send somebody; this says which machine is worth watching
        across every site it stands on, which is the view a maker's warranty argument needs.
        """
        if days < 1:
            raise ValidationError("days must be at least one", days=days)
        cutoff = self.clock.now() - timedelta(days=days)
        rollups: dict[str, _UnitRollup] = {}
        models: dict[str, tuple[str, str]] = {}
        for row in self._readings.latest_readings_by_unit():
            unit_id = str(row["unit_id"])
            rollup = rollups.setdefault(
                unit_id,
                _UnitRollup(
                    customer_code=str(row["customer_code"]),
                    customer_name=str(row["customer_name"]),
                    site_code=str(row["site_code"]),
                    in_warranty=_in_warranty(row, self.clock.now()),
                ),
            )
            models[unit_id] = (str(row["manufacturer"]), str(row["model_code"]))
            level = THRESHOLDS[MeasurementKind(str(row["kind"]))].level_for(int(row["value_milli"]))
            if _rank(level) > _rank(rollup.level):
                rollup.level = level
            rollup.newest = max(rollup.newest, str(row["taken_at"]))
        summaries: dict[tuple[str, str], ModelCondition] = {}
        for unit_id, rollup in rollups.items():
            key = models[unit_id]
            current = summaries.get(key)
            summaries[key] = ModelCondition(
                manufacturer=key[0],
                model_code=key[1],
                monitored=(current.monitored if current else 0) + 1,
                at_risk=(current.at_risk if current else 0)
                + (1 if _rank(rollup.level) >= _rank(ConditionLevel.ALERT) else 0),
                at_alarm=(current.at_alarm if current else 0)
                + (1 if rollup.level is ConditionLevel.ALARM else 0),
                quiet=(current.quiet if current else 0)
                + (1 if from_iso(rollup.newest) < cutoff else 0),
            )
        return sorted(
            summaries.values(),
            key=lambda row: (-row.at_risk, -row.at_alarm, row.manufacturer, row.model_code),
        )

    def condition(self, unit_id: str) -> UnitCondition:
        """A unit's condition, with its serial and customer for the report."""
        return self._condition_from(self._readings.unit_row(unit_id))

    def flagged_units(self) -> list[UnitCondition]:
        """Every unit whose latest readings reach alert or alarm, worst first."""
        flagged = [
            condition
            for condition in (
                self._condition_from(row) for row in self._readings.units_with_readings()
            )
            if _rank(condition.level) >= _rank(ConditionLevel.ALERT)
        ]
        flagged.sort(key=lambda item: _rank(item.level), reverse=True)
        return flagged

    def _condition_from(self, row: sqlite3.Row) -> UnitCondition:
        unit_id = str(row["unit_id"])
        readings = tuple(self._readings.latest_per_kind(unit_id))
        level = ConditionLevel.NORMAL
        for reading in readings:
            candidate = level_of(reading)
            if _rank(candidate) > _rank(level):
                level = candidate
        return UnitCondition(
            unit_id=unit_id,
            serial_number=str(row["serial_number"]),
            customer_code=str(row["customer_code"]),
            level=level,
            readings=readings,
        )

    def by_customer(self, *, days: int = 30) -> list[CustomerCondition]:
        """Condition exposure per customer: what is at risk, and what has gone quiet."""
        if days < 1:
            raise ValidationError("days must be at least one", days=days)
        cutoff = self.clock.now() - timedelta(days=days)
        rollups: dict[str, _UnitRollup] = {}
        for row in self._readings.latest_readings_by_unit():
            unit_id = str(row["unit_id"])
            rollup = rollups.setdefault(
                unit_id,
                _UnitRollup(
                    customer_code=str(row["customer_code"]),
                    customer_name=str(row["customer_name"]),
                    in_warranty=_in_warranty(row, self.clock.now()),
                    site_code=str(row["site_code"]),
                ),
            )
            level = THRESHOLDS[MeasurementKind(str(row["kind"]))].level_for(int(row["value_milli"]))
            if _rank(level) > _rank(rollup.level):
                rollup.level = level
            rollup.newest = max(rollup.newest, str(row["taken_at"]))
        summaries: dict[str, CustomerCondition] = {}
        for rollup in rollups.values():
            current = summaries.get(rollup.customer_code)
            summaries[rollup.customer_code] = CustomerCondition(
                customer_code=rollup.customer_code,
                customer_name=rollup.customer_name,
                monitored=(current.monitored if current else 0) + 1,
                at_risk=(current.at_risk if current else 0)
                + (1 if _rank(rollup.level) >= _rank(ConditionLevel.ALERT) else 0),
                at_alarm=(current.at_alarm if current else 0)
                + (1 if rollup.level is ConditionLevel.ALARM else 0),
                quiet=(current.quiet if current else 0)
                + (1 if from_iso(rollup.newest) < cutoff else 0),
                at_risk_in_warranty=(current.at_risk_in_warranty if current else 0)
                + (
                    1
                    if _rank(rollup.level) >= _rank(ConditionLevel.ALERT) and rollup.in_warranty
                    else 0
                ),
            )
        return sorted(
            summaries.values(),
            key=lambda item: (item.at_alarm, item.at_risk, item.quiet, item.customer_code),
            reverse=True,
        )

    def stale(self, days: int) -> list[UnitCondition]:
        """Monitored units whose newest reading is older than `days`.

        A unit with no readings at all is not listed: it is unmonitored rather than
        out of date, and the two need different work.
        """
        if days < 1:
            raise ValidationError("days must be at least one", days=days)
        cutoff = self.clock.now() - timedelta(days=days)
        return [
            self._condition_from(row)
            for row in self._readings.units_with_latest_reading()
            if from_iso(str(row["newest"])) < cutoff
        ]

    def count(self) -> int:
        return self._readings.count()


def _in_warranty(row: sqlite3.Row, day: datetime) -> bool:
    """Whether a unit row's warranty still covers `day`, read the same way everywhere."""
    commissioned = row["commissioned_at"]
    months = int(row["warranty_months"] or 0)
    if commissioned is None or months == 0:
        return False
    return day <= add_months(from_iso(str(commissioned)), months)


def _rank(level: ConditionLevel) -> int:
    return {
        ConditionLevel.UNJUDGED: 0,
        ConditionLevel.NORMAL: 1,
        ConditionLevel.ALERT: 2,
        ConditionLevel.ALARM: 3,
    }[level]


__all__ = [
    "THRESHOLDS",
    "ConditionLevel",
    "ConditionService",
    "CustomerCondition",
    "Trend",
    "UnitCondition",
    "level_of",
]
