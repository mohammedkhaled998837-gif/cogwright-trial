"""The warranties that run out inside a window, in the shop's calendar days."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from tests.workshop import Workshop

from cogwright.domain.equipment import EquipmentService
from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_warranty_ending_inside_the_window_is_listed(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """The fixture unit was commissioned in 2023 with twelve months, so it ended long ago."""
    assert shop.equipment.warranties_ending(within_days=3650) == []

    # A clock six months after commissioning, with a window that reaches the year's end.
    early = EquipmentService(database, FixedClock(datetime(2023, 6, 1, tzinfo=timezone.utc)), audit)
    ending = early.warranties_ending(within_days=400)

    assert [row["serial_number"] for row in ending] == ["SN-1"]
    assert ending[0]["site_code"] == "MAIN"
    assert ending[0]["ends_on"] == "2024-01-01"


def test_a_warranty_already_over_is_not_listed(shop: Workshop) -> None:
    """A unit out of warranty is a different conversation, so it is not on this list."""
    assert shop.equipment.warranties_ending(within_days=365) == []


def test_a_negative_window_is_refused(shop: Workshop) -> None:
    """A window that looks backwards would list nothing and say the shop has no warranties."""
    with pytest.raises(ValidationError, match="within_days"):
        shop.equipment.warranties_ending(within_days=-1)
