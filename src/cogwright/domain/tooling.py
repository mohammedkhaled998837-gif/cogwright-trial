"""Measuring instruments: registering them, calibrating them, and using them on a job.

The rule that matters is the last one. A job cannot be released on readings taken with
an instrument whose calibration had lapsed on the day it was used, because the reading
is not evidence. The check is a single SQL statement over the recorded uses, so it
cannot be forgotten by a caller that skips a step.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from cogwright.domain.base import Service
from cogwright.specs.clock import Clock, day_of, from_iso
from cogwright.specs.enums import ToolKind
from cogwright.specs.errors import ConflictError, RuleViolationError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.records.tooling import (
    TOOL_PREFIX,
    TOOL_USE_PREFIX,
    CalibrationEntry,
    Tool,
    ToolUse,
)
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.tooling import ToolRepository, ToolUseRepository
from cogwright.store.workorders import WorkOrderRepository

ENTITY = "tool"
USE_ENTITY = "tool_use"


def as_day(text: str) -> str:
    """Read a plain date and store it as midnight UTC, refusing anything else."""
    cleaned = text.strip()
    parts = cleaned.split("-")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise ValidationError("a date looks like YYYY-MM-DD", value=text)
    year, month, day = (int(part) for part in parts)
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        raise ValidationError("that date does not exist", value=text)
    return f"{year:04d}-{month:02d}-{day:02d}T00:00:00.000Z"


class ToolService(Service):
    """Maintains the instrument register and records what was used where."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._tools = ToolRepository(database)
        self._uses = ToolUseRepository(database)
        self._orders = WorkOrderRepository(database)

    def register(
        self,
        *,
        actor: str,
        serial: str,
        name: str,
        kind: ToolKind,
        calibration_months: int,
    ) -> Tool:
        actor = self.require_actor(actor)
        with self.database.transaction():
            if self._tools.find_by_serial(serial) is not None:
                raise ConflictError("a tool with that serial already exists", serial=serial.strip())
            stamp = self.stamp()
            tool = Tool(
                id=new_id(TOOL_PREFIX),
                serial=serial,
                name=name,
                kind=kind,
                calibration_months=calibration_months,
                created_at=stamp,
                updated_at=stamp,
            )
            self._tools.add(tool)
            self.record(
                actor=actor,
                action="tool.register",
                entity=ENTITY,
                entity_id=tool.id,
                payload={"serial": tool.serial, "kind": kind.value},
            )
        return tool

    def calibrate(self, serial: str, *, actor: str, calibrated_on: str) -> Tool:
        """Record a calibration dated today or earlier."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            tool = self._tools.by_serial(serial)
            day = as_day(calibrated_on)
            if from_iso(day) > self.clock.now():
                raise RuleViolationError(
                    "a calibration cannot be dated in the future",
                    serial=tool.serial,
                    calibrated_on=calibrated_on,
                )
            if tool.retired:
                raise RuleViolationError(
                    "a retired instrument cannot be calibrated back into service",
                    serial=tool.serial,
                )
            updated = replace(tool, calibrated_on=day, updated_at=self.stamp())
            self._tools.save(updated)
            self.record(
                actor=actor,
                action="tool.calibrate",
                entity=ENTITY,
                entity_id=tool.id,
                payload={"calibrated_on": calibrated_on, "due_on": updated.calibration_due_on},
            )
        return updated

    def calibration_history(self, serial: str, *, limit: int = 50) -> list[CalibrationEntry]:
        """Every calibration recorded for one instrument, newest first.

        The instrument keeps only its latest date, so the log is the only place the sequence
        survives. It is what an assessor asks for: not whether the gauge is in calibration
        today, but whether it was, and who signed for it.
        """
        if limit < 1:
            raise ValidationError("limit must be at least 1", limit=limit)
        tool = self._tools.by_serial(serial)
        entries = self.audit.history(entity=ENTITY, entity_id=tool.id, limit=limit * 2)
        return [
            CalibrationEntry(
                at=entry.at,
                calibrated_on=str(entry.payload.get("calibrated_on", "")),
                due_on=None
                if entry.payload.get("due_on") is None
                else str(entry.payload["due_on"]),
                actor=entry.actor,
            )
            for entry in entries
            if entry.action == "tool.calibrate"
        ][:limit]

    def retire(self, serial: str, *, actor: str) -> Tool:
        actor = self.require_actor(actor)
        with self.database.transaction():
            tool = self._tools.by_serial(serial)
            if tool.retired:
                raise RuleViolationError("that instrument is already retired", serial=tool.serial)
            updated = replace(tool, retired=True, updated_at=self.stamp())
            self._tools.save(updated)
            self.record(
                actor=actor,
                action="tool.retire",
                entity=ENTITY,
                entity_id=tool.id,
                payload={"serial": tool.serial},
            )
        return updated

    def tools(
        self, *, kind: ToolKind | None = None, include_retired: bool = False, limit: int = 100
    ) -> list[Tool]:
        return self._tools.list(kind=kind, include_retired=include_retired, limit=limit)

    def tool_by_serial(self, serial: str) -> Tool:
        return self._tools.by_serial(serial)

    def record_use(self, work_order_id: str, *, actor: str, serial: str, used_on: str) -> ToolUse:
        """Record that an instrument was used on a job on a given day."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            tool = self._tools.by_serial(serial)
            if tool.retired:
                raise RuleViolationError(
                    "a retired instrument cannot be used on a job", serial=tool.serial
                )
            use = ToolUse(
                id=new_id(TOOL_USE_PREFIX),
                work_order_id=order.id,
                tool_id=tool.id,
                used_on=as_day(used_on),
                recorded_at=self.stamp(),
                recorded_by=actor,
            )
            self._uses.add(use)
            self.record(
                actor=actor,
                action="tool.use",
                entity=USE_ENTITY,
                entity_id=use.id,
                payload={"work_order": order.number, "serial": tool.serial, "used_on": used_on},
            )
        return use

    def due_for_calibration(self, *, within_days: int = 30) -> list[Tool]:
        """Instruments whose calibration lapses within the window, soonest first.

        The day it lapses is the day to act on it, so an instrument that lapses today stays on the
        list all day: an instrument that vanishes at the hour it lapses is one nobody was warned
        about. The window is counted in the shop's calendar days, not in UTC ones.
        """
        if within_days < 0:
            raise ValidationError("within_days must not be negative", within_days=within_days)
        today = self.clock.today()
        horizon = today + timedelta(days=within_days)
        due: list[Tool] = []
        for tool in self.tools(include_retired=False):
            expires = tool.calibration_due_on
            if expires is None:
                continue
            day = day_of(from_iso(expires), self.clock.zone)
            if today <= day <= horizon:
                due.append(tool)
        due.sort(key=lambda tool: tool.calibration_due_on or "")
        return due

    def due_by_kind(self, *, within_days: int = 30) -> list[dict[str, object]]:
        """The instruments falling due inside the window, counted by kind, soonest lapse first.

        The register says which instrument to send out; this says whether the shop is short of one
        kind of gauge, which is a purchase rather than a phone call.
        """
        grouped: dict[ToolKind, list[Tool]] = {}
        for tool in self.due_for_calibration(within_days=within_days):
            grouped.setdefault(tool.kind, []).append(tool)
        rows: list[dict[str, object]] = [
            {
                "kind": kind.value,
                "tools": len(tools),
                "soonest_due_on": min(tool.calibration_due_on or "" for tool in tools),
                "serials": sorted(tool.serial for tool in tools),
            }
            for kind, tools in grouped.items()
        ]
        return sorted(rows, key=lambda row: (str(row["soonest_due_on"]), str(row["kind"])))

    def uses(self, work_order_id: str) -> list[ToolUse]:
        return self._uses.list_for(work_order_id)

    def uses_with_serials(self, work_order_id: str) -> list[dict[str, object]]:
        """Every use on a job, named by the instrument's serial, with its calibration state."""
        return [
            {
                "serial": str(row["serial"]),
                "used_on": str(row["used_on"]),
                "recorded_by": str(row["recorded_by"]),
                "in_calibration": bool(row["in_calibration"]),
            }
            for row in self._uses.list_for_with_serials(work_order_id)
        ]

    def uncalibrated_uses(self, work_order_id: str) -> list[dict[str, str]]:
        """Instruments used on a job outside their calibration window."""
        return [
            {
                "serial": str(row["serial"]),
                "used_on": str(row["used_on"]),
                "calibrated_on": str(row["calibrated_on"] or ""),
            }
            for row in self._uses.uncalibrated_uses(work_order_id)
        ]
