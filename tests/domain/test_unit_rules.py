"""One rule, every path: a scrapped unit is refused by whoever reads the unit."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.condition import ConditionService
from cogwright.domain.unit_rules import refuse_a_scrapped_unit
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import MeasurementKind, UnitStatus
from cogwright.specs.errors import RuleViolationError
from cogwright.specs.hours import Hours
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


def test_the_rule_refuses_only_a_scrapped_unit() -> None:
    """The helper is the rule: in service passes, scrapped refuses, and it says what."""
    refuse_a_scrapped_unit(status=UnitStatus.IN_SERVICE.value, action="measured")
    with pytest.raises(RuleViolationError, match="cannot be measured"):
        refuse_a_scrapped_unit(status=UnitStatus.SCRAPPED.value, action="measured")


def test_every_entry_point_refuses_the_same_rule(database: Database, clock: FixedClock) -> None:
    """Taking in, metering and measuring all refuse a scrapped unit, through one rule."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.equipment.change_status(shop.unit.id, actor="ops", status=UnitStatus.SCRAPPED)

    with pytest.raises(RuleViolationError, match="cannot be metered"):
        shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("99"))

    with pytest.raises(RuleViolationError, match="cannot be measured"):
        ConditionService(database, clock, AuditTrail(database, clock)).record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.VIBRATION_VELOCITY,
            value_milli=1000,
            taken_at="2026-03-04T00:00:00Z",
        )

    with pytest.raises(RuleViolationError, match="cannot be taken in"):
        shop.orders.open(actor="ops", unit_id=shop.unit.id, reported_fault="noisy")
