"""Condition readings: recorded as evidence, judged against published thresholds."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.condition import ConditionLevel, ConditionService, level_of
from cogwright.domain.equipment import EquipmentService
from cogwright.domain.tooling import ToolService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import MeasurementKind, Priority, ToolKind, UnitStatus
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def conditions(database: Database, clock: FixedClock, audit: AuditTrail) -> ConditionService:
    return ConditionService(database, clock, audit)


def test_a_reading_is_recorded_and_judged(
    shop: Workshop, conditions: ConditionService, audit: AuditTrail
) -> None:
    reading = conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=4_800,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    assert reading.value() == 4.8
    assert level_of(reading) is ConditionLevel.ALERT
    assert audit.history(entity="condition_reading", entity_id=reading.id)[0].payload["level"] == (
        "alert"
    )


def test_the_thresholds_separate_alert_from_alarm(
    shop: Workshop, conditions: ConditionService
) -> None:
    alert = conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.BEARING_TEMPERATURE,
        value_milli=85_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    alarm = conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.BEARING_TEMPERATURE,
        value_milli=96_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    assert level_of(alert) is ConditionLevel.ALERT
    assert level_of(alarm) is ConditionLevel.ALARM


def test_a_kind_without_thresholds_is_recorded_but_not_judged(
    shop: Workshop, conditions: ConditionService
) -> None:
    reading = conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.WINDING_RESISTANCE,
        value_milli=999_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    assert level_of(reading) is ConditionLevel.UNJUDGED
    assert ConditionLevel.UNJUDGED.value == "unjudged"
    assert conditions.flagged_units() == []


def test_a_reading_from_a_lapsed_instrument_is_refused(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    tools = ToolService(database, shop.clock, audit)
    tools.register(
        actor="metrology",
        serial="VM-001",
        name="Vibration meter",
        kind=ToolKind.VIBRATION_METER,
        calibration_months=12,
    )
    tools.calibrate("VM-001", actor="metrology", calibrated_on="2024-01-01")
    with pytest.raises(RuleViolationError, match="out of calibration"):
        conditions.record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.VIBRATION_VELOCITY,
            value_milli=3_000,
            taken_at="2026-03-03T00:00:00.000Z",
            tool_serial="VM-001",
        )
    assert conditions.count() == 0


def test_a_reading_from_a_calibrated_instrument_is_accepted(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    tools = ToolService(database, shop.clock, audit)
    tools.register(
        actor="metrology",
        serial="VM-002",
        name="Vibration meter",
        kind=ToolKind.VIBRATION_METER,
        calibration_months=24,
    )
    tools.calibrate("VM-002", actor="metrology", calibrated_on="2025-06-01")
    reading = conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=2_000,
        taken_at="2026-03-03T00:00:00.000Z",
        tool_serial="VM-002",
    )
    assert reading.tool_id is not None
    assert level_of(reading) is ConditionLevel.NORMAL


def test_a_negative_reading_is_refused(shop: Workshop, conditions: ConditionService) -> None:
    with pytest.raises(ValidationError, match="negative"):
        conditions.record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.SHAFT_RUNOUT,
            value_milli=-1,
            taken_at="2026-03-03T00:00:00.000Z",
        )


def test_the_latest_reading_of_each_kind_is_what_counts(
    shop: Workshop, conditions: ConditionService
) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=8_000,
        taken_at="2026-01-01T00:00:00.000Z",
    )
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=3_000,
        taken_at="2026-03-01T00:00:00.000Z",
    )
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.BEARING_TEMPERATURE,
        value_milli=70_000,
        taken_at="2026-03-02T00:00:00.000Z",
    )
    latest = conditions.latest(shop.unit.id)
    assert len(latest) == 2
    assert {reading.kind for reading in latest} == {
        MeasurementKind.VIBRATION_VELOCITY,
        MeasurementKind.BEARING_TEMPERATURE,
    }
    assert conditions.condition(shop.unit.id).level is ConditionLevel.NORMAL


def test_a_unit_is_flagged_when_a_latest_reading_reaches_alarm(
    shop: Workshop, conditions: ConditionService
) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=7_500,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    flagged = conditions.flagged_units()
    assert [item.serial_number for item in flagged] == ["SN-1"]
    assert flagged[0].level is ConditionLevel.ALARM
    assert flagged[0].customer_code == "ACME"


def test_the_worst_level_wins_across_kinds(shop: Workshop, conditions: ConditionService) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=5_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.BEARING_TEMPERATURE,
        value_milli=99_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    assert conditions.condition(shop.unit.id).level is ConditionLevel.ALARM


def test_a_condition_names_the_unit_and_its_customer(
    shop: Workshop, conditions: ConditionService
) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=1_000,
        taken_at="2026-03-01T00:00:00.000Z",
    )
    condition = conditions.condition(shop.unit.id)
    assert condition.serial_number == "SN-1"
    assert condition.customer_code == "ACME"


def test_history_is_filtered_by_kind(shop: Workshop, conditions: ConditionService) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=1_000,
        taken_at="2026-03-01T00:00:00.000Z",
    )
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.SHAFT_RUNOUT,
        value_milli=20_000,
        taken_at="2026-03-02T00:00:00.000Z",
    )
    assert len(conditions.readings(shop.unit.id)) == 2
    assert len(conditions.readings(shop.unit.id, kind=MeasurementKind.SHAFT_RUNOUT)) == 1


def test_a_trend_reports_the_move_between_the_first_and_last_reading(
    shop: Workshop, conditions: ConditionService
) -> None:
    for day, value in (("2026-01-01", 3_000), ("2026-02-01", 4_100), ("2026-03-01", 5_800)):
        conditions.record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.VIBRATION_VELOCITY,
            value_milli=value,
            taken_at=f"{day}T00:00:00.000Z",
        )
    trend = conditions.trend(shop.unit.id, MeasurementKind.VIBRATION_VELOCITY)
    assert trend.serial_number == "SN-1"
    assert [reading.value() for reading in trend.readings] == [3.0, 4.1, 5.8]
    assert trend.change == 2_800
    assert trend.rising


def test_a_trend_with_one_reading_says_nothing_about_direction(
    shop: Workshop, conditions: ConditionService
) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.SHAFT_RUNOUT,
        value_milli=20_000,
        taken_at="2026-03-01T00:00:00.000Z",
    )
    trend = conditions.trend(shop.unit.id, MeasurementKind.SHAFT_RUNOUT)
    assert len(trend.readings) == 1
    assert trend.change == 0
    assert not trend.rising


def test_a_stale_reading_is_listed_and_a_recent_one_is_not(
    shop: Workshop, conditions: ConditionService
) -> None:
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=2_000,
        taken_at="2026-03-01T00:00:00.000Z",
    )
    # The workshop clock is frozen at 2026-03-04, so a reading from the 1st is three
    # days old: stale at two days, current at seven.
    assert [item.serial_number for item in conditions.stale(2)] == ["SN-1"]
    assert conditions.stale(7) == []


def test_a_unit_nobody_has_measured_is_not_called_stale(
    shop: Workshop, conditions: ConditionService
) -> None:
    assert conditions.stale(1) == []


def test_a_stale_window_shorter_than_a_day_is_refused(
    shop: Workshop, conditions: ConditionService
) -> None:
    with pytest.raises(ValidationError, match="at least one"):
        conditions.stale(0)


def test_a_scrapped_unit_is_not_measured(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    equipment = EquipmentService(database, shop.clock, audit)
    equipment.change_status(shop.unit.id, actor="ops", status=UnitStatus.SCRAPPED)
    with pytest.raises(RuleViolationError, match="scrapped"):
        conditions.record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.VIBRATION_VELOCITY,
            value_milli=2_000,
            taken_at="2026-03-03T00:00:00.000Z",
        )
    assert conditions.count() == 0


def test_exposure_is_counted_per_customer(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    equipment = EquipmentService(database, shop.clock, audit)
    second = equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2025-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=9_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    conditions.record_reading(
        second.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=2_000,
        taken_at="2026-01-01T00:00:00.000Z",
    )
    exposure = conditions.by_customer(days=30)
    assert len(exposure) == 1
    summary = exposure[0]
    assert summary.customer_code == "ACME"
    assert summary.monitored == 2
    assert summary.at_risk == 1
    assert summary.at_alarm == 1
    assert summary.quiet == 1
    # Both units were commissioned in 2023 and 2025 with twelve months of warranty, and
    # the workshop clock stands in March 2026, so neither is covered any more.
    assert summary.at_risk_in_warranty == 0


def test_an_exposure_window_shorter_than_a_day_is_refused(
    shop: Workshop, conditions: ConditionService
) -> None:
    with pytest.raises(ValidationError, match="at least one"):
        conditions.by_customer(days=0)


def test_a_reading_can_be_taken_under_a_job(shop: Workshop, conditions: ConditionService) -> None:
    order = shop.orders.open(actor="ops", unit_id=shop.unit.id, priority=Priority.NORMAL)
    reading = conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=5_200,
        taken_at="2026-03-03T00:00:00.000Z",
        work_order_id=order.id,
    )
    assert reading.work_order_id == order.id
    assert [row.id for row in conditions.for_work_order(order.id)] == [reading.id]


def test_a_reading_cannot_be_filed_under_another_unit_job(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    equipment = EquipmentService(database, shop.clock, audit)
    other = equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2025-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    order = shop.orders.open(actor="ops", unit_id=other.id, priority=Priority.NORMAL)
    with pytest.raises(RuleViolationError, match="different unit"):
        conditions.record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.VIBRATION_VELOCITY,
            value_milli=5_200,
            taken_at="2026-03-03T00:00:00.000Z",
            work_order_id=order.id,
        )
    assert conditions.for_work_order(order.id) == []


def test_a_unit_inside_its_warranty_is_counted_separately(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    equipment = EquipmentService(database, shop.clock, audit)
    covered = equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-3",
        commissioned_at="2026-01-01T00:00:00.000Z",
        warranty_months=24,
    )
    conditions.record_reading(
        covered.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=9_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    summary = conditions.by_customer(days=30)[0]
    assert summary.at_alarm == 1
    assert summary.at_risk_in_warranty == 1


def test_a_unit_without_a_warranty_term_is_never_in_warranty(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    equipment = EquipmentService(database, shop.clock, audit)
    bare = equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-4",
        commissioned_at="2026-01-01T00:00:00.000Z",
    )
    assert not bare.in_warranty_on(shop.clock.now())
    conditions.record_reading(
        bare.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=9_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    assert conditions.by_customer(days=30)[0].at_risk_in_warranty == 0


def test_receivable_buckets_follow_the_due_date() -> None:
    from cogwright.domain.reports import receivable_bucket

    assert receivable_bucket(0) == "current"
    assert receivable_bucket(1) == "1-30"
    assert receivable_bucket(30) == "1-30"
    assert receivable_bucket(31) == "31-60"
    assert receivable_bucket(90) == "61-90"
    assert receivable_bucket(91) == "90+"


def test_an_open_quotation_window_shorter_than_zero_is_refused(
    database: Database, clock: FixedClock
) -> None:
    from cogwright.domain.reports import ReportService
    from cogwright.specs.errors import ValidationError

    reports = ReportService(database, clock)
    assert reports.open_quotations() == []
    assert reports.open_quotations(days=7) == []
    with pytest.raises(ValidationError, match="must not be negative"):
        reports.open_quotations(days=-1)


def test_the_quoting_service_refuses_an_impossible_configuration(
    database: Database, clock: FixedClock, audit: AuditTrail
) -> None:
    from cogwright.domain.quoting import QuotingService
    from cogwright.specs.errors import MoneyError

    with pytest.raises(MoneyError, match="tax rate"):
        QuotingService(database, clock, audit, tax_rate_basis_points=-1)
    with pytest.raises(MoneyError, match="at least one day"):
        QuotingService(database, clock, audit, quote_valid_days=0)


def test_exposure_can_be_counted_per_site(
    shop: Workshop, conditions: ConditionService, database: Database, audit: AuditTrail
) -> None:
    """A customer with three plants wants to know which one is the problem."""
    equipment = EquipmentService(database, shop.clock, audit)
    second = equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2025-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=9_000,
        taken_at="2026-03-03T00:00:00.000Z",
    )
    conditions.record_reading(
        second.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=2_000,
        taken_at="2026-01-01T00:00:00.000Z",
    )

    rows = conditions.by_site(days=30)
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].monitored == 2
    assert rows[0].at_risk == 1
    assert rows[0].at_alarm == 1
    assert rows[0].quiet == 1


def test_a_site_window_shorter_than_a_day_is_refused(
    shop: Workshop, conditions: ConditionService
) -> None:
    """The site view reads the same window rule as the customer view."""
    with pytest.raises(ValidationError, match="at least one"):
        conditions.by_site(days=0)


def test_a_site_with_no_reading_is_in_no_condition_report(
    shop: Workshop, conditions: ConditionService
) -> None:
    """A site nobody has read is not a site at risk."""
    assert conditions.by_site(days=30) == []
