"""The day an instrument lapses is the day it is still on the list to act on."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.tooling import ToolService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import ToolKind
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_an_instrument_that_lapses_today_stays_on_the_list_all_day(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """It lapses at five in the morning and the shift runs all day: a list that drops it at the
    hour it lapses is a list nobody is warned by."""
    tools = ToolService(database, shop.clock, audit)
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.calibrate("TW-001", actor="metrology", calibrated_on="2025-03-04")

    evening = ToolService(database, FixedClock(shop.clock.now() + timedelta(hours=17)), audit)

    assert [tool.serial for tool in evening.due_for_calibration(within_days=0)] == ["TW-001"]


def test_the_window_is_counted_in_the_shop_days(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    """An instrument lapsing a minute after the shop's midnight belongs to tomorrow, not today."""
    tools = ToolService(database, shop.clock, audit)
    tools.register(
        actor="metrology",
        serial="TW-002",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.calibrate("TW-002", actor="metrology", calibrated_on="2025-03-04")
    cairo = ToolService(database, FixedClock(shop.clock.now(), "Africa/Cairo"), audit)

    # The lapse instant is 2026-03-04T05:06:07.890Z, which is seven in the morning in Cairo,
    # so a window of no days reaches the fourth of March there as well.
    assert [tool.serial for tool in cairo.due_for_calibration(within_days=0)] == ["TW-002"]
