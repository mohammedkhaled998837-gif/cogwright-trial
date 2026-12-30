"""Measuring instruments and the calibration that makes their readings usable.

A reading taken with an instrument whose calibration has lapsed is not evidence. The
record keeps the calibration date and the interval rather than a stored "valid until",
so validity is always computed against the day the instrument was actually used.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cogwright.specs.calendar import add_months
from cogwright.specs.clock import from_iso, to_iso
from cogwright.specs.enums import ToolKind
from cogwright.specs.errors import ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records.text import require_text

TOOL_PREFIX = "tool"
TOOL_USE_PREFIX = "tluse"


@dataclass(frozen=True)
class CalibrationEntry:
    """One calibration as the log recorded it: when it was done, and the day it lapses."""

    at: str
    calibrated_on: str
    due_on: str | None
    actor: str


@dataclass(frozen=True)
class Tool:
    """One instrument, with the calibration interval it is kept to."""

    id: str
    serial: str
    name: str
    kind: ToolKind
    calibration_months: int
    calibrated_on: str | None = None
    retired: bool = False
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, TOOL_PREFIX)
        object.__setattr__(self, "serial", require_text(self.serial, "serial", maximum=64))
        object.__setattr__(self, "name", require_text(self.name, "name", maximum=120))
        if not isinstance(self.kind, ToolKind):
            raise ValidationError("kind must be one of the instrument kinds", value=repr(self.kind))
        if isinstance(self.calibration_months, bool) or not isinstance(
            self.calibration_months, int
        ):
            raise ValidationError("calibration_months must be an integer")
        if self.calibration_months < 0:
            raise ValidationError("calibration_months must not be negative")

    @property
    def calibration_due_on(self) -> str | None:
        """The last day the instrument's calibration is valid, or None if never calibrated."""
        if self.calibrated_on is None:
            return None
        return to_iso(add_months(from_iso(self.calibrated_on), self.calibration_months))

    def is_calibrated_on(self, day: str) -> bool:
        """Whether a reading taken on `day` can be trusted.

        A reading taken before the instrument's last calibration is as unusable as one
        taken after the calibration lapsed: in both cases nobody has shown the
        instrument was reading true that day.
        """
        if self.calibrated_on is None or self.retired:
            return False
        due = self.calibration_due_on
        if due is None:
            # A calibration date without a due date is an unusable record: nobody has
            # shown the instrument was reading true on that day either.
            return False
        return from_iso(self.calibrated_on) <= from_iso(day) <= from_iso(due)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "serial": self.serial,
            "name": self.name,
            "kind": self.kind.value,
            "calibration_months": self.calibration_months,
            "calibrated_on": self.calibrated_on,
            "calibration_due_on": self.calibration_due_on,
            "retired": self.retired,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ToolUse:
    """An instrument used on a job, and the day it was used."""

    id: str
    work_order_id: str
    tool_id: str
    used_on: str
    recorded_at: str
    recorded_by: str

    def __post_init__(self) -> None:
        parse_id(self.id, TOOL_USE_PREFIX)
        parse_id(self.work_order_id, "wo")
        parse_id(self.tool_id, TOOL_PREFIX)
        object.__setattr__(
            self, "recorded_by", require_text(self.recorded_by, "recorded_by", maximum=80)
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "work_order_id": self.work_order_id,
            "tool_id": self.tool_id,
            "used_on": self.used_on,
            "recorded_at": self.recorded_at,
            "recorded_by": self.recorded_by,
        }
