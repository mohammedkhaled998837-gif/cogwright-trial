"""Condition readings: what the instruments measured on a running machine.

Values are stored in thousandths of the measurement's unit, so a vibration of
4.5 mm/s RMS is the integer 4500 and no reading is ever rounded on the way in. The
thresholds live in the domain layer, not here: a record is a fact, a threshold is a
policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import MeasurementKind
from cogwright.specs.errors import ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records.text import require_text
from cogwright.specs.records.work import WORK_ORDER_PREFIX

READING_PREFIX = "cnd"


@dataclass(frozen=True)
class ConditionReading:
    """One measurement of one kind on one unit, with who took it and with what."""

    id: str
    unit_id: str
    kind: MeasurementKind
    value_milli: int
    taken_at: str
    taken_by: str
    tool_id: str | None = None
    work_order_id: str | None = None
    note: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, READING_PREFIX)
        parse_id(self.unit_id, "unit")
        if not isinstance(self.kind, MeasurementKind):
            raise ValidationError("kind must be a measurement kind", value=repr(self.kind))
        if isinstance(self.value_milli, bool) or not isinstance(self.value_milli, int):
            raise ValidationError("a reading is an integer count of thousandths")
        if self.value_milli < 0:
            raise ValidationError("a reading must not be negative", value=self.value_milli)
        if self.tool_id is not None:
            parse_id(self.tool_id, "tool")
        if self.work_order_id is not None:
            parse_id(self.work_order_id, WORK_ORDER_PREFIX)
        object.__setattr__(self, "taken_by", require_text(self.taken_by, "taken_by", maximum=80))
        object.__setattr__(
            self, "note", require_text(self.note, "note", maximum=500, allow_empty=True)
        )

    def value(self) -> float:
        """The reading in its own unit, for display only."""
        return round(self.value_milli / 1000, 3)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "unit_id": self.unit_id,
            "kind": self.kind.value,
            "value_milli": self.value_milli,
            "value": self.value(),
            "taken_at": self.taken_at,
            "taken_by": self.taken_by,
            "tool_id": self.tool_id,
            "work_order_id": self.work_order_id,
            "note": self.note,
        }
