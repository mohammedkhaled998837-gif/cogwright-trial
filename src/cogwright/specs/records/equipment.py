"""Equipment: the manufacturer's model and the serialised unit built to it."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from cogwright.specs.calendar import add_months
from cogwright.specs.clock import from_iso
from cogwright.specs.enums import UnitStatus
from cogwright.specs.errors import ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import parse_id
from cogwright.specs.records.text import require_code, require_text

MODEL_PREFIX = "mdl"
UNIT_PREFIX = "unit"


@dataclass(frozen=True)
class EquipmentModel:
    """A manufacturer's design: what the shop expects to see on the nameplate."""

    id: str
    manufacturer: str
    model_code: str
    rated_power_watts: int = 0
    rated_speed_rpm: int = 0
    bearing_bore_hundredths_mm: int = 0
    service_interval: Hours = field(default_factory=lambda: Hours(200_000))
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, MODEL_PREFIX)
        object.__setattr__(
            self, "manufacturer", require_text(self.manufacturer, "manufacturer", maximum=80)
        )
        object.__setattr__(self, "model_code", require_code(self.model_code, "model_code"))
        for attribute in ("rated_power_watts", "rated_speed_rpm", "bearing_bore_hundredths_mm"):
            value = getattr(self, attribute)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValidationError(
                    f"{attribute} must be a non-negative integer", field=attribute
                )
        if self.service_interval.hundredths <= 0:
            raise ValidationError("service interval must be a positive duration")

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "manufacturer": self.manufacturer,
            "model_code": self.model_code,
            "rated_power_watts": self.rated_power_watts,
            "rated_speed_rpm": self.rated_speed_rpm,
            "bearing_bore_hundredths_mm": self.bearing_bore_hundredths_mm,
            "service_interval": self.service_interval.to_json(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class EquipmentUnit:
    """One serialised machine, installed somewhere, with its own history."""

    id: str
    model_id: str
    site_id: str
    serial_number: str
    tag: str = ""
    status: UnitStatus = UnitStatus.IN_SERVICE
    commissioned_at: str | None = None
    warranty_months: int = 0
    running: Hours = field(default_factory=Hours.zero)
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, UNIT_PREFIX)
        parse_id(self.model_id, MODEL_PREFIX)
        parse_id(self.site_id, "site")
        object.__setattr__(
            self,
            "serial_number",
            require_text(self.serial_number, "serial_number", maximum=64),
        )
        object.__setattr__(self, "tag", require_text(self.tag, "tag", maximum=40, allow_empty=True))
        if isinstance(self.warranty_months, bool) or not isinstance(self.warranty_months, int):
            raise ValidationError("warranty_months must be an integer")
        if self.warranty_months < 0:
            raise ValidationError("warranty_months must not be negative")
        if self.running.is_negative:
            raise ValidationError("running hours must not be negative")

    @property
    def warranty_expires_at(self) -> datetime | None:
        """When the warranty runs out, or None when the unit has none on record."""
        if self.commissioned_at is None or self.warranty_months == 0:
            return None
        return add_months(from_iso(self.commissioned_at), self.warranty_months)

    def in_warranty_on(self, day: datetime) -> bool:
        """Whether the warranty still covers work done on `day`.

        A unit with no commissioning date or no warranty term is out of warranty: an
        unrecorded warranty is not a claim the shop can make.

        The last day of the warranty is covered all day. Comparing the two instants would end
        the warranty at the hour the term ran out - five in the morning in the shop that
        commissioned it - and refuse a claim made that afternoon on the same day.
        """
        expires = self.warranty_expires_at
        return expires is not None and day.date() <= expires.date()

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "model_id": self.model_id,
            "site_id": self.site_id,
            "serial_number": self.serial_number,
            "tag": self.tag,
            "status": self.status.value,
            "commissioned_at": self.commissioned_at,
            "warranty_months": self.warranty_months,
            "running": self.running.to_json(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
