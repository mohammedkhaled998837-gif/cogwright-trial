"""The export statements, read back from a real shop.

A CSV is only worth taking if it says the same thing the report says, so the statements that
count something are checked here against a shop walked through the real services rather than
against a hand-built row.
"""

from __future__ import annotations

from datetime import timedelta

from tests.workshop import Workshop

from cogwright.domain.condition import ConditionService
from cogwright.domain.tooling import ToolService
from cogwright.domain.workorders import WorkOrderService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import (
    DefectCode,
    MeasurementKind,
    Severity,
    ToolKind,
    WorkOrderState,
)
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.export import export_rows


def test_the_rework_export_counts_a_machine_that_came_back(
    database: Database, clock: FixedClock
) -> None:
    """The technician who released the job carries the return, five days later."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)
    later = WorkOrderService(
        database, clock.advance(timedelta(days=5)), AuditTrail(database, clock)
    )
    later.open(actor="ops", unit_id=shop.unit.id, reported_fault="same fault again")

    rows = export_rows(database, "rework-technicians")
    assert [row["technician"] for row in rows] == ["tech.ahmed"]
    assert rows[0]["releases"] == "1"
    assert rows[0]["reworks"] == "1"
    assert rows[0]["rate_percent"] == "100.0"
    assert rows[0]["average_days_to_return"] == "5.0"


def test_the_site_export_puts_the_return_on_the_address(
    database: Database, clock: FixedClock
) -> None:
    """The same return, read by where the machine stands rather than by who worked on it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)
    later = WorkOrderService(
        database, clock.advance(timedelta(days=5)), AuditTrail(database, clock)
    )
    later.open(actor="ops", unit_id=shop.unit.id, reported_fault="same fault again")

    rows = export_rows(database, "rework-sites")
    assert [row["site"] for row in rows] == ["MAIN"]
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["releases"] == "1"
    assert rows[0]["reworks"] == "1"
    assert rows[0]["rate_percent"] == "100.0"


def test_the_labour_export_adds_the_hours_up_by_month(
    database: Database, clock: FixedClock
) -> None:
    """The month is the day the work was done, not the day it was written down."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()

    rows = export_rows(database, "labour-months")
    assert [row["month"] for row in rows] == ["2026-03"]
    assert rows[0]["lines"] == "1"
    assert rows[0]["hours"] == "1.50"
    assert rows[0]["value"] == "67.50"


def test_the_fault_export_counts_the_code_that_came_back(
    database: Database, clock: FixedClock
) -> None:
    """Two findings of one code on one machine, ninety days apart, is one repeat."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)
    later = WorkOrderService(
        database, clock.advance(timedelta(days=10)), AuditTrail(database, clock)
    )
    second = later.open(actor="ops", unit_id=shop.unit.id, reported_fault="rough again")
    later.record_finding(
        second.id,
        actor="tech",
        defect_code=DefectCode.BEARING_WEAR,
        severity=Severity.MAJOR,
        description="drive end bearing rough again",
    )

    rows = {row["defect_code"]: row for row in export_rows(database, "repeat-fault-codes")}
    assert rows["bearing_wear"]["findings"] == "2"
    assert rows["bearing_wear"]["repeats"] == "1"
    assert rows["bearing_wear"]["repeat_percent"] == "50.0"


def test_the_service_export_counts_the_hours_left(database: Database, clock: FixedClock) -> None:
    """A machine that has not run yet has its whole service interval left."""
    shop = Workshop(database, clock, AuditTrail(database, clock))

    rows = export_rows(database, "service-due-units")
    assert [row["serial_number"] for row in rows] == [shop.unit.serial_number]
    assert rows[0]["model_code"] == "NK-65"
    assert rows[0]["running_hours"] == "0.00"
    assert rows[0]["hours_left"] == "4000.00"
    assert rows[0]["service_due"] == "no"


def test_the_condition_export_gathers_the_readings_by_month(
    database: Database, clock: FixedClock
) -> None:
    """Two readings of one kind in one month, with the spread the trend is read from."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    conditions = ConditionService(database, clock, AuditTrail(database, clock))
    for value in (3_100, 3_900):
        conditions.record_reading(
            shop.unit.id,
            actor="tech",
            kind=MeasurementKind.VIBRATION_VELOCITY,
            value_milli=value,
            taken_at="2026-03-02T09:00:00.000Z",
        )

    rows = export_rows(database, "condition-months")
    assert [row["month"] for row in rows] == ["2026-03"]
    assert rows[0]["kind"] == "vibration_velocity"
    assert rows[0]["readings"] == "2"
    assert rows[0]["average"] == "3.500"
    assert rows[0]["lowest"] == "3.100"
    assert rows[0]["highest"] == "3.900"


def test_the_parts_export_adds_up_what_the_jobs_used(database: Database, clock: FixedClock) -> None:
    """Two bearings at cost and at price, with the margin the two leave."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()

    rows = export_rows(database, "parts-usage")
    assert [row["sku"] for row in rows] == ["BRG-6205"]
    assert rows[0]["quantity"] == "2"
    assert rows[0]["cost"] == "25.00"
    assert rows[0]["charged"] == "42.00"
    assert rows[0]["margin"] == "17.00"


def test_the_site_money_export_reads_the_address_on_its_own(
    database: Database, clock: FixedClock
) -> None:
    """One bill at one address, nothing paid against it yet."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    shop.billing.invoice(order, actor="ops")

    rows = export_rows(database, "site-money")
    assert [row["site"] for row in rows] == ["MAIN"]
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["bills"] == "1"
    assert rows[0]["paid"] == "0.00"
    assert rows[0]["outstanding"] == rows[0]["invoiced"]


def test_the_repeat_unit_export_names_the_machine(database: Database, clock: FixedClock) -> None:
    """The unit that carried the return is the one the file points at."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)
    later = WorkOrderService(
        database, clock.advance(timedelta(days=10)), AuditTrail(database, clock)
    )
    second = later.open(actor="ops", unit_id=shop.unit.id, reported_fault="rough again")
    later.record_finding(
        second.id,
        actor="tech",
        defect_code=DefectCode.BEARING_WEAR,
        severity=Severity.MAJOR,
        description="drive end bearing rough again",
    )

    rows = export_rows(database, "repeat-fault-units")
    assert [row["serial_number"] for row in rows] == ["SN-1"]
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["model_code"] == "NK-65"
    assert rows[0]["findings"] == "2"
    assert rows[0]["repeats"] == "1"


def test_the_condition_kinds_export_counts_the_readings(
    database: Database, clock: FixedClock
) -> None:
    """One kind of measurement on one machine, with the worst reading beside it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    conditions = ConditionService(database, clock, AuditTrail(database, clock))
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.BEARING_TEMPERATURE,
        value_milli=61_500,
        taken_at="2026-03-02T09:00:00.000Z",
    )

    rows = export_rows(database, "condition-kinds")
    assert [row["kind"] for row in rows] == ["bearing_temperature"]
    assert rows[0]["readings"] == "1"
    assert rows[0]["units"] == "1"
    assert rows[0]["average"] == "61.500"
    assert rows[0]["worst"] == "61.500"


def test_the_quote_export_adds_the_quotations_up_by_month(
    database: Database, clock: FixedClock
) -> None:
    """One quotation in the month it was issued, with the labour and parts it carried."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()

    rows = export_rows(database, "quote-months")
    assert [row["month"] for row in rows] == ["2026-03"]
    assert rows[0]["quotations"] == "1"
    assert rows[0]["labour"] == "67.50"
    assert rows[0]["parts"] == "42.00"


def test_the_invoice_export_adds_the_bills_up_by_month(
    database: Database, clock: FixedClock
) -> None:
    """One bill in the month it was issued, unpaid, with the tax beside it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    rows = export_rows(database, "invoice-months")
    assert [row["month"] for row in rows] == ["2026-03"]
    assert rows[0]["bills"] == "1"
    assert rows[0]["paid"] == "0.00"
    assert rows[0]["invoiced"] == f"{invoice.total.minor / 100:.2f}"


def test_the_labour_days_export_puts_the_hours_on_the_day_they_were_done(
    database: Database, clock: FixedClock
) -> None:
    """The day the work was done, not the day the record was written."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()

    rows = export_rows(database, "labour-days")
    assert [row["day"] for row in rows] == ["2026-03-03"]
    assert rows[0]["lines"] == "1"
    assert rows[0]["hours"] == "1.50"
    assert rows[0]["value"] == "67.50"


def test_the_tool_export_counts_the_readings_taken_on_each_instrument(
    database: Database, clock: FixedClock
) -> None:
    """A reading carries the instrument that took it, so the meter gets the credit."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    tools = ToolService(database, clock, AuditTrail(database, clock))
    conditions = ConditionService(database, clock, AuditTrail(database, clock))
    tools.register(
        actor="ops",
        serial="VM-1",
        name="Vibration meter",
        kind=ToolKind.VIBRATION_METER,
        calibration_months=24,
    )
    tools.calibrate("VM-1", actor="ops", calibrated_on="2025-06-01")
    conditions.record_reading(
        shop.unit.id,
        actor="tech",
        kind=MeasurementKind.VIBRATION_VELOCITY,
        value_milli=3_100,
        taken_at="2026-03-03T09:00:00.000Z",
        tool_serial="VM-1",
    )

    rows = export_rows(database, "tool-usage")
    assert [row["serial"] for row in rows] == ["VM-1"]
    assert rows[0]["kind"] == "vibration_meter"
    assert rows[0]["readings"] == "1"
    assert rows[0]["last_used"] == "2026-03-03"


def test_the_site_aging_export_spreads_the_debt_over_the_buckets(
    database: Database, clock: FixedClock
) -> None:
    """A bill that is not due yet sits in the current bucket, and nowhere else."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    rows = export_rows(database, "aging-sites")
    assert [row["site"] for row in rows] == ["MAIN"]
    buckets = ["current", "1_30", "31_60", "61_90", "90_plus"]
    assert sum(float(rows[0][bucket]) for bucket in buckets) == float(rows[0]["total"])
    assert rows[0]["total"] == f"{invoice.total.minor / 100:.2f}"


def test_the_credit_export_adds_the_notes_up_by_month(
    database: Database, clock: FixedClock
) -> None:
    """One credit note in the month it was raised, with the money it gave back."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.credit(invoice.number, actor="ops", amount=Money(1_000), reason="goodwill")

    rows = export_rows(database, "credit-months")
    assert [row["month"] for row in rows] == ["2026-03"]
    assert rows[0]["notes"] == "1"
    assert rows[0]["credited"] == "10.00"


def test_the_refund_export_adds_the_money_back_up_by_month(
    database: Database, clock: FixedClock
) -> None:
    """A refund on a paid bill is money out, and the month it left is the month it counts in."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.billing.refund(invoice.number, actor="ops", amount=Money(500), reason="overcharged")

    rows = export_rows(database, "refund-months")
    assert [row["month"] for row in rows] == ["2026-03"]
    assert rows[0]["refunds"] == "1"
    assert rows[0]["refunded"] == "5.00"


def test_the_write_off_export_groups_the_money_by_reason(
    database: Database, clock: FixedClock
) -> None:
    """What the shop gave up, gathered under the reason it recorded."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.write_off(invoice.number, actor="ops", reason="customer gone", amount=Money(500))

    rows = export_rows(database, "write-off-reasons")
    assert [row["reason"] for row in rows] == ["customer gone"]
    assert rows[0]["write_offs"] == "1"
    assert rows[0]["written_off"] == "5.00"


def test_the_quote_state_export_adds_the_quotations_up_by_state(
    database: Database, clock: FixedClock
) -> None:
    """One accepted quotation, which is what a released job leaves behind."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()

    rows = export_rows(database, "quote-states")
    assert [row["state"] for row in rows] == ["accepted"]
    assert rows[0]["quotations"] == "1"
    assert rows[0]["labour"] == "67.50"
    assert rows[0]["parts"] == "42.00"


def test_the_technician_export_puts_the_hours_on_the_month_and_the_person(
    database: Database, clock: FixedClock
) -> None:
    """One technician, one month, with the hours they booked and what they were worth."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()

    rows = export_rows(database, "technician-months")
    assert [row["technician"] for row in rows] == ["tech.ahmed"]
    assert rows[0]["month"] == "2026-03"
    assert rows[0]["hours"] == "1.50"
    assert rows[0]["value"] == "67.50"


def test_the_site_work_export_reads_the_jobs_and_the_money(
    database: Database, clock: FixedClock
) -> None:
    """One billed job at one address, with nothing left open on it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")

    rows = export_rows(database, "site-work")
    assert [row["site"] for row in rows] == ["MAIN"]
    assert rows[0]["jobs"] == "1"
    assert rows[0]["open_jobs"] == "0"
    assert rows[0]["invoiced"] == f"{invoice.total.minor / 100:.2f}"
