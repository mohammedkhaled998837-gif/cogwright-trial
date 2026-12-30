"""The units whose next service falls inside a window of running hours."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ValidationError
from cogwright.specs.hours import Hours
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_a_unit_near_its_service_point_is_listed(shop: Workshop) -> None:
    """The fixture unit sits at 3900 of its 4000 hours, so a hundred hours of window finds it."""
    shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("3900"))

    due = shop.equipment.services_due_within(hours=200)

    assert [row["serial_number"] for row in due] == ["SN-1"]
    assert due[0]["remaining"] == 100
    assert due[0]["next_service"] == "4000.00"


def test_a_unit_far_from_its_service_point_is_not_listed(shop: Workshop) -> None:
    """A unit with a full interval ahead of it is not a call to make this week."""
    shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("1000"))

    assert shop.equipment.services_due_within(hours=200) == []


def test_a_negative_window_is_refused(shop: Workshop) -> None:
    """A window of negative hours would list nothing and say every machine is fine."""
    with pytest.raises(ValidationError, match="hours"):
        shop.equipment.services_due_within(hours=-1)
