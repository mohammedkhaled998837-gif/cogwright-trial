"""The last day of a warranty is covered all day, not until the hour the term ran out."""

from __future__ import annotations

from datetime import datetime, timezone

from cogwright.specs.enums import UnitStatus
from cogwright.specs.records import EquipmentUnit


def _unit(commissioned: str, months: int) -> EquipmentUnit:
    return EquipmentUnit(
        id="unit_01HF7YAT00000G40R40M30E209",
        model_id="mdl_01HF7YAT00000G40R40M30E209",
        site_id="site_01HF7YAT00000G40R40M30E209",
        serial_number="SN-1",
        status=UnitStatus.IN_SERVICE,
        commissioned_at=commissioned,
        warranty_months=months,
    )


def test_work_done_late_on_the_last_day_is_still_covered() -> None:
    """The term ends at five in the morning; the claim is made that afternoon, same day."""
    unit = _unit("2023-01-01T05:06:07.890Z", 12)
    afternoon = datetime(2024, 1, 1, 17, 0, tzinfo=timezone.utc)

    assert unit.in_warranty_on(afternoon) is True


def test_the_day_after_is_not_covered() -> None:
    """A day later is a different claim, and the shop does not carry it."""
    unit = _unit("2023-01-01T05:06:07.890Z", 12)
    next_day = datetime(2024, 1, 2, 9, 0, tzinfo=timezone.utc)

    assert unit.in_warranty_on(next_day) is False
