"""The unit register: every machine with the site it stands at."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.hours import Hours
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_the_register_names_the_site_and_the_meter(shop: Workshop) -> None:
    """The list is read against a site visit, so the site and the meter lead."""
    shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("1250"))

    rows = shop.equipment.unit_register()

    assert [row["serial_number"] for row in rows] == ["SN-1"]
    assert rows[0]["site_code"] == "MAIN"
    assert rows[0]["status"] == "in_service"
    assert rows[0]["running"] == "1250.00"


def test_the_register_can_be_narrowed_to_one_site(shop: Workshop) -> None:
    """A site code that has no machines answers with nothing, not with the whole register."""
    assert shop.equipment.unit_register(site_code="MAIN")
    assert shop.equipment.unit_register(site_code="ELSEWHERE") == []
