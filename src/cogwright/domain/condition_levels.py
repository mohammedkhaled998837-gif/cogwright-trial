"""What a reading means: the levels, the published thresholds, and the judgement.

The thresholds are shop policy, not physics, and they are written down as such. Each kind
of measurement has an alert level (plan the work) and an alarm level (act now); a kind
with no published threshold is recorded but never judged, which is honest where a
threshold would be invented.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from cogwright.specs.enums import MeasurementKind
from cogwright.specs.records.condition import ConditionReading


class ConditionLevel(str, Enum):
    """How much attention a reading deserves."""

    NORMAL = "normal"
    ALERT = "alert"
    ALARM = "alarm"
    UNJUDGED = "unjudged"


@dataclass(frozen=True)
class Thresholds:
    """The alert and alarm levels for one kind of measurement, in thousandths."""

    alert: int | None
    alarm: int | None

    def level_for(self, value_milli: int) -> ConditionLevel:
        if self.alarm is not None and value_milli >= self.alarm:
            return ConditionLevel.ALARM
        if self.alert is not None and value_milli >= self.alert:
            return ConditionLevel.ALERT
        if self.alert is None and self.alarm is None:
            return ConditionLevel.UNJUDGED
        return ConditionLevel.NORMAL


#: Shop policy, in the measurement's own unit times one thousand.
THRESHOLDS: dict[MeasurementKind, Thresholds] = {
    MeasurementKind.VIBRATION_VELOCITY: Thresholds(alert=4_500, alarm=7_100),
    MeasurementKind.VIBRATION_ACCELERATION: Thresholds(alert=5_000, alarm=10_000),
    MeasurementKind.BEARING_TEMPERATURE: Thresholds(alert=80_000, alarm=95_000),
    MeasurementKind.SHAFT_RUNOUT: Thresholds(alert=50_000, alarm=100_000),
    MeasurementKind.WINDING_RESISTANCE: Thresholds(alert=None, alarm=None),
}


def level_of(reading: ConditionReading) -> ConditionLevel:
    """The level a reading reaches against the published thresholds."""
    return THRESHOLDS[reading.kind].level_for(reading.value_milli)


__all__ = ["THRESHOLDS", "ConditionLevel", "Thresholds", "level_of"]
