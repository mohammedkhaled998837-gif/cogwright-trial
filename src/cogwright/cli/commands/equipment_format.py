"""The shapes the equipment commands print."""

from __future__ import annotations

import sys
from decimal import Decimal, InvalidOperation

from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import ValidationError
from cogwright.specs.records import EquipmentModel, EquipmentUnit


def _emit_model(model: EquipmentModel, as_json: bool) -> None:
    if as_json:
        emit_json(model.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", model.id],
            ["manufacturer", model.manufacturer],
            ["model code", model.model_code],
            ["rated power (W)", str(model.rated_power_watts)],
            ["rated speed (rpm)", str(model.rated_speed_rpm)],
            ["bearing bore (mm)", f"{model.bearing_bore_hundredths_mm / 100:.2f}"],
            ["service interval", model.service_interval.render()],
        ],
        sys.stdout,
    )


def _emit_unit(unit: EquipmentUnit, as_json: bool) -> None:
    if as_json:
        emit_json(unit.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", unit.id],
            ["serial", unit.serial_number],
            ["tag", unit.tag],
            ["status", unit.status.value],
            ["model", unit.model_id],
            ["site", unit.site_id],
            ["commissioned", unit.commissioned_at or ""],
            ["warranty months", str(unit.warranty_months)],
            ["running hours", unit.running.render()],
        ],
        sys.stdout,
    )


def _hundredths(text: str) -> int:
    """Read millimetres as an exact count of hundredths."""
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError) as invalid:
        raise ValidationError(
            "bore must be a decimal number of millimetres", value=text
        ) from invalid
    if value < 0:
        raise ValidationError("bore must not be negative", value=text)
    scaled = value * 100
    if scaled != scaled.to_integral_value():
        raise ValidationError("bore is finer than a hundredth of a millimetre", value=text)
    return int(scaled)


def _iso_date(text: str | None) -> str | None:
    """Accept a plain date and store it as midnight UTC, refusing anything else."""
    if text is None:
        return None
    cleaned = text.strip()
    parts = cleaned.split("-")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        raise ValidationError("commissioning date must be YYYY-MM-DD", value=text)
    year, month, day = (int(part) for part in parts)
    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise ValidationError("commissioning date is out of range", value=text)
    return f"{year:04d}-{month:02d}-{day:02d}T00:00:00.000Z"
