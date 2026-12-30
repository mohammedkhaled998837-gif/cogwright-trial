"""Instruments: calibration windows, retirement, and the release gate they enforce."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.tooling import ToolService, as_day
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import ToolKind, WorkOrderState
from cogwright.specs.errors import ConflictError, RuleViolationError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def tools(database: Database, clock: FixedClock, audit: AuditTrail) -> ToolService:
    return ToolService(database, clock, audit)


def test_a_date_is_read_as_midnight_utc() -> None:
    assert as_day("2026-03-04") == "2026-03-04T00:00:00.000Z"
    with pytest.raises(ValidationError, match="YYYY-MM-DD"):
        as_day("04/03/2026")
    with pytest.raises(ValidationError, match="does not exist"):
        as_day("2026-13-01")


def test_registering_an_instrument_audits_it(tools: ToolService, audit: AuditTrail) -> None:
    tool = tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench 20-100 Nm",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    assert tools.tool_by_serial("TW-001") == tool
    assert tool.calibration_due_on is None
    assert audit.history(entity="tool", entity_id=tool.id)[0].action == "tool.register"


def test_a_duplicate_serial_is_a_conflict(tools: ToolService) -> None:
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    with pytest.raises(ConflictError, match="already exists"):
        tools.register(
            actor="metrology",
            serial="TW-001",
            name="Another",
            kind=ToolKind.MICROMETER,
            calibration_months=6,
        )


def test_calibration_sets_the_window(tools: ToolService) -> None:
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    calibrated = tools.calibrate("TW-001", actor="metrology", calibrated_on="2026-01-15")
    assert calibrated.calibrated_on == "2026-01-15T00:00:00.000Z"
    assert calibrated.calibration_due_on == "2027-01-15T00:00:00.000Z"
    assert calibrated.is_calibrated_on("2026-06-01T00:00:00.000Z")
    assert not calibrated.is_calibrated_on("2027-02-01T00:00:00.000Z")
    # A reading taken before the last calibration is no more usable than one taken
    # after the calibration lapsed: nobody has shown the instrument was true that day.
    assert not calibrated.is_calibrated_on("2025-12-31T00:00:00.000Z")
    assert calibrated.is_calibrated_on("2026-01-15T00:00:00.000Z")


def test_the_calibration_history_keeps_every_date(tools: ToolService) -> None:
    """The instrument holds its latest date; the log holds the sequence, newest first."""
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.calibrate("TW-001", actor="metrology", calibrated_on="2025-01-15")
    tools.calibrate("TW-001", actor="metrology", calibrated_on="2026-01-15")

    history = tools.calibration_history("TW-001")

    assert [entry.calibrated_on for entry in history] == [
        "2026-01-15",
        "2025-01-15",
    ]
    assert history[0].due_on == "2027-01-15T00:00:00.000Z"
    assert history[0].actor == "metrology"
    assert tools.calibration_history("TW-001", limit=1) == history[:1]


def test_an_instrument_never_calibrated_has_an_empty_history(tools: ToolService) -> None:
    """Nothing in the log is not the same as a calibration on record."""
    tools.register(
        actor="metrology",
        serial="TW-002",
        name="Micrometer",
        kind=ToolKind.MICROMETER,
        calibration_months=6,
    )

    assert tools.calibration_history("TW-002") == []
    with pytest.raises(ValidationError):
        tools.calibration_history("TW-002", limit=0)


def test_the_due_list_can_be_counted_by_kind(tools: ToolService) -> None:
    """Two torque wrenches falling due read as one shortage, not two phone calls."""
    for serial, kind, months in (
        ("TW-001", ToolKind.TORQUE_WRENCH, 12),
        ("TW-002", ToolKind.TORQUE_WRENCH, 12),
        ("MIC-001", ToolKind.MICROMETER, 12),
    ):
        tools.register(
            actor="metrology",
            serial=serial,
            name=serial,
            kind=kind,
            calibration_months=months,
        )
        tools.calibrate(serial, actor="metrology", calibrated_on="2026-01-15")

    rows = tools.due_by_kind(within_days=365)

    assert [row["kind"] for row in rows] == ["micrometer", "torque_wrench"]
    assert [row["tools"] for row in rows] == [1, 2]
    assert rows[1]["serials"] == ["TW-001", "TW-002"]
    assert rows[0]["soonest_due_on"] == "2027-01-15T00:00:00.000Z"
    assert tools.due_by_kind(within_days=0) == []


def test_a_future_calibration_is_refused(tools: ToolService) -> None:
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    with pytest.raises(RuleViolationError, match="future"):
        tools.calibrate("TW-001", actor="metrology", calibrated_on="2026-12-31")


def test_a_retired_instrument_cannot_be_calibrated_back(tools: ToolService) -> None:
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.retire("TW-001", actor="metrology")
    with pytest.raises(RuleViolationError, match="retired"):
        tools.calibrate("TW-001", actor="metrology", calibrated_on="2026-01-15")


def test_retiring_twice_is_refused(tools: ToolService) -> None:
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.retire("TW-001", actor="metrology")
    with pytest.raises(RuleViolationError, match="already retired"):
        tools.retire("TW-001", actor="metrology")
    assert [tool.serial for tool in tools.tools()] == []
    assert len(tools.tools(include_retired=True)) == 1


def test_using_a_retired_instrument_is_refused(shop: Workshop, tools: ToolService) -> None:
    order_id = shop.diagnosed()
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.retire("TW-001", actor="metrology")
    with pytest.raises(RuleViolationError, match="retired"):
        tools.record_use(order_id, actor="tech", serial="TW-001", used_on="2026-03-03")


def test_release_is_blocked_when_an_instrument_was_out_of_calibration(
    shop: Workshop, tools: ToolService
) -> None:
    order_id = shop.approved()
    tools.register(
        actor="metrology",
        serial="VM-001",
        name="Vibration meter",
        kind=ToolKind.VIBRATION_METER,
        calibration_months=12,
    )
    tools.calibrate("VM-001", actor="metrology", calibrated_on="2024-01-01")
    tools.record_use(order_id, actor="tech", serial="VM-001", used_on="2026-03-03")
    lapsed = tools.uncalibrated_uses(order_id)
    assert [row["serial"] for row in lapsed] == ["VM-001"]
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.IN_PROGRESS)
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.INSPECTION)
    with pytest.raises(RuleViolationError, match="out of calibration") as raised:
        shop.orders.transition(order_id, actor="ops", target=WorkOrderState.RELEASED)
    assert raised.value.context["instruments"] == [
        {"serial": "VM-001", "used_on": "2026-03-03T00:00:00.000Z"}
    ]
    assert shop.orders.get(order_id).state is WorkOrderState.INSPECTION


def test_release_passes_once_the_instrument_is_in_calibration(
    shop: Workshop, tools: ToolService
) -> None:
    tools.register(
        actor="metrology",
        serial="VM-001",
        name="Vibration meter",
        kind=ToolKind.VIBRATION_METER,
        calibration_months=12,
    )
    tools.calibrate("VM-001", actor="metrology", calibrated_on="2026-01-01")
    order_id = shop.approved()
    tools.record_use(order_id, actor="tech", serial="VM-001", used_on="2026-03-03")
    assert tools.uncalibrated_uses(order_id) == []
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.IN_PROGRESS)
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.INSPECTION)
    released = shop.orders.transition(order_id, actor="ops", target=WorkOrderState.RELEASED)
    assert released.state is WorkOrderState.RELEASED


def test_a_duplicate_use_is_refused(shop: Workshop, tools: ToolService) -> None:
    order_id = shop.diagnosed()
    tools.register(
        actor="metrology",
        serial="DG-001",
        name="Dial gauge",
        kind=ToolKind.DIAL_GAUGE,
        calibration_months=24,
    )
    tools.record_use(order_id, actor="tech", serial="DG-001", used_on="2026-03-03")
    with pytest.raises(ConflictError, match="already recorded"):
        tools.record_use(order_id, actor="tech", serial="DG-001", used_on="2026-03-03")
    assert len(tools.uses(order_id)) == 1


def test_an_instrument_that_was_never_calibrated_blocks_release(
    shop: Workshop, tools: ToolService
) -> None:
    order_id = shop.approved()
    tools.register(
        actor="metrology",
        serial="BC-001",
        name="Borescope",
        kind=ToolKind.BORESCOPE,
        calibration_months=12,
    )
    tools.record_use(order_id, actor="tech", serial="BC-001", used_on="2026-03-03")
    assert [row["serial"] for row in tools.uncalibrated_uses(order_id)] == ["BC-001"]
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.IN_PROGRESS)
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.INSPECTION)
    with pytest.raises(RuleViolationError, match="out of calibration"):
        shop.orders.transition(order_id, actor="ops", target=WorkOrderState.RELEASED)
    assert shop.orders.get(order_id).state is WorkOrderState.INSPECTION


def test_the_clock_advances_past_a_calibration(
    shop: Workshop, database: Database, audit: AuditTrail
) -> None:
    tools = ToolService(database, shop.clock, audit)
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=6,
    )
    tools.calibrate("TW-001", actor="metrology", calibrated_on="2025-01-01")
    later = ToolService(database, FixedClock(shop.clock.now() + timedelta(days=400)), audit)
    assert later.tool_by_serial("TW-001").is_calibrated_on("2026-03-03T00:00:00.000Z") is False


def test_an_instrument_inside_the_window_is_due_soon(tools: ToolService) -> None:
    tools.register(
        actor="metrology",
        serial="TW-001",
        name="Torque wrench",
        kind=ToolKind.TORQUE_WRENCH,
        calibration_months=12,
    )
    tools.calibrate("TW-001", actor="metrology", calibrated_on="2025-02-01")
    # The workshop clock stands at 2026-03-04; this calibration lapses 2026-02-01, so it
    # has already lapsed and belongs to the "stop using it" list, not this one.
    assert tools.due_for_calibration(within_days=30) == []
    tools.calibrate("TW-001", actor="metrology", calibrated_on="2025-03-15")
    due = tools.due_for_calibration(within_days=30)
    assert [tool.serial for tool in due] == ["TW-001"]


def test_a_negative_window_is_refused(tools: ToolService) -> None:
    with pytest.raises(ValidationError, match="within_days"):
        tools.due_for_calibration(within_days=-1)
